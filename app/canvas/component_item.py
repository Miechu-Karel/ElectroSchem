"""Rysowanie pojedynczego symbolu bez logiki narzędzi i zapisu projektu.

Współrzędne symbolu są współrzędnymi sceny: 20 jednostek = jedna kratka 5 mm.
Znikanie i smugi najłatwiej wywołać malowaniem poza boundingRect; dlatego
osobno przechowujemy dokładne pole wyboru i obrys z marginesem pióra.
"""
from __future__ import annotations

import math
from html import escape
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject
from app.libraries.built_in import get_definition, item_name, LibraryItem, PinSpec
from app.core.led_colors import color_label

GRID_STEP = 20
CABLE_NAMES={'Kabel USB','Kabel Męsko-Żeński','Kabel Żeńsko-Żeński','Kabel Męsko-Męski'}


def bottom_sockets(definition):
    if definition.layout in {"usb", "board", "board_external"}:
        return False
    return "Arduino" in definition.name or "Raspberry Pi" in definition.name or definition.name.startswith("Port USB") or definition.name=="Port Lightning"

def socket_strip(definition,rect):
    top=definition.name.startswith(("Port USB","Port Lightning")) and definition.pins and all(pin.y==definition.height/2 for pin in definition.pins)
    return rect.adjusted(0,-40,0,0) if top else rect.adjusted(0,0,0,40)


class ComponentItem(QGraphicsObject):
    """Klikalny, obracany symbol z rzeczywistą listą elektrycznych pinów."""

    def __init__(self, component, on_position_changed=None, language="en", standard="EN", custom_components=None):
        super().__init__()
        self.component = component
        self.on_position_changed = None
        self.language, self.standard = language, standard
        self.asset_case=next((raw.get('asset',{}).get('case') for raw in (custom_components or []) if raw.get('id')==component.library_id),None)
        self.asset_payload=next((raw.get('asset') for raw in (custom_components or []) if raw.get('id')==component.library_id),None)
        from app.libraries.built_in import get_instance_definition
        try: self.definition = get_instance_definition(component, custom_components)
        except ValueError: self.definition=get_definition(component.library_id,custom_components)
        if self.definition is None:
            # Brak definicji nie kasuje elementu starego projektu. Pozostaje
            # czytelny blok oznaczony ?, zamiast niewidocznej instancji.
            self.definition = LibraryItem(component.library_id, "Nieznany element", "", "Unknown element", "Cmp", "module", (), 120, 80)
        self.name = item_name(self.definition, language)
        self.category = self.definition.category
        # Dla prostych symboli pole wyboru opisuje sam symbol, a nie długi
        # tekst wariantu katalogowego. Wszystkie wymiary są wielokrotnością
        # kratki 20 jednostek (z zapasem jednej kratki dla wyprowadzeń).
        self._symbol_rect = self.symbol_rect(self.definition)
        self._hit_rect = self.selection_rect(self.definition, show_name=component.show_name)
        self.setData(0, "component")
        self.setData(1, component.id)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                      QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        # Inicjalizacja nie zgłasza zmiany modelu zanim widok zdąży wpisać
        # obiekt do swojego słownika silnych referencji.
        self.setPos(component.x, component.y)
        self.setRotation(component.rotation)
        # Mikrokontrolery wracają do pełnego rozmiaru katalogowego. Ich piny
        # pozostają na rzeczywistych krawędziach dużego symbolu.
        self.on_position_changed = on_position_changed
        self.update_labels()

    def boundingRect(self):
        # Okrąg pinu ma promień 1.6, połowa pióra kolejne 0.675.
        # Zapas obejmuje również podpis obrócony wokół narożnika. Nie wpływa
        # to na pole zaznaczenia (shape() używa dokładnego _hit_rect), ale
        # chroni QGraphicsView przed obcięciem/artefaktami po odświeżeniu.
        rect=self._hit_rect.adjusted(-10, -10, 10, 10)
        if self.definition.symbol=="rf_antenna_tx":
            rect=rect.united(QRectF(-1000,-1050,2000,2000))
        if self.definition.symbol == "motor":
            # Motor pin labels sit outside the symbol body, but must still be
            # included in the repaint bounds without enlarging its hit box.
            rect=rect.united(QRectF(-120,-40,240,80))
        if self.asset_case:
            from app.canvas.case_shapes import outline
            body,strokes=outline(self.asset_case['shapes'])
            rect=rect.united(body.boundingRect().adjusted(-10,-10,10,10)).united(strokes.boundingRect())
            for pin in self.definition.pins: rect=rect.united(QRectF(pin.x-10,pin.y-15,90,30))
        if self.definition.name in CABLE_NAMES:
            a,b=self.cable_points()
            rect=rect.united(QRectF(a,b).normalized().adjusted(-30,-30,30,110))
        return rect

    def cable_points(self):
        prefix='usb_' if self.definition.name=='Kabel USB' else 'jumper_'
        def coordinate(key,default):
            try:
                number=float(self.component.properties.get(key,default))
                return number if math.isfinite(number) and abs(number)<1e6 else default
            except (ValueError,TypeError): return default
        return tuple(QPointF(coordinate(prefix+side+'_x',x),coordinate(prefix+side+'_y',0)) for side,x in (('a',-75),('b',75)))

    @staticmethod
    def symbol_rect(definition):
        """Obwiednia symbolu na siatce, niezależna od długości jego nazwy.

        Niesymetryczny symbol nie potrzebuje lustrzanego pustego zapasu.
        Końcówki pinów pozostają objęte polem; kreski mogą wystawać o kilka
        jednostek, co uwzględnia osobno boundingRect (obszar odmalowania).
        """
        rectangles = {
            **{key: (-40, -20, 80, 40) for key in (
                "resistor", "variable_resistor", "capacitor", "polar_capacitor", "inductor",
                "crystal", "diode", "zener", "schottky", "led", "thermistor",
                "buzzer", "npn", "pnp", "nmos", "pmos", "switch", "spdt")},
            "potentiometer": (-40, -40, 80, 60),
            "ldr": (-40, -40, 80, 60),
            "battery": (-40, -20, 80, 40),
            "thyristor": (-40, -20, 80, 60),
            "triac": (-40, -20, 80, 60),
            "ground": (-20, -20, 40, 40), "power": (-20, -20, 40, 40),
            "relay": (-100, -40, 200, 80), "opto": (-40, -20, 80, 40),
            "magnet_coil": (-100, -40, 200, 40),
            "rgb": (-80, -60, 160, 120), "motor": (-80, -40, 160, 80),
            "logic_input": (-20, -20, 60, 40),
            "logic_output": (-40, -20, 60, 40),
            "meter": (-40, -20, 80, 40),
            "match": (-60, -40, 120, 80),
            "ultrasonic_target": (-60, -40, 120, 80),
            "motion_target": (-40, -60, 80, 120),
            "ir_remote": (-40, -80, 80, 160),
        }
        if definition.symbol.startswith("gate_"):
            return QRectF(-20, -20, 40, 40)
        if definition.symbol == "rf_antenna_tx":
            return QRectF(-40,-90,80,150)
        if definition.symbol == "dip_switch":
            ys=[p.y for p in definition.pins]
            return QRectF(-40,min(ys)-10,80,max(ys)-min(ys)+20)
        if definition.symbol == "rf_antenna_rx":
            return QRectF(-40,-60,80,80)
        if definition.name == "Fotodioda":
            return QRectF(-40,-40,80,60)
        if definition.name == "Fototranzystor NPN":
            return QRectF(-40,-40,80,80)
        if definition.symbol in {"led", "battery"}:
            return QRectF(-40, -40, 80, 60)
        if definition.symbol in rectangles:
            return QRectF(*rectangles[definition.symbol])
        return QRectF(-definition.width/2, -definition.height/2,
                      definition.width, definition.height)

    @classmethod
    def selection_rect(cls, definition, show_name=True, show_values=True):
        core = cls.symbol_rect(definition)
        internal = definition.symbol in {"module", "ic", "connector"}
        hit = cls.catalog_layout(definition, core, definition.name,
                                 show_name and not internal, "")[0]
        return hit.united(socket_strip(definition, core)) if bottom_sockets(definition) else hit

    @staticmethod
    def name_rows(text, width):
        font=QFont("Arial"); font.setPixelSize(11)
        metrics=QFontMetricsF(font)
        lines=[]
        for line in str(text).splitlines():
            lines.extend(ComponentItem._wrap_line(line,metrics,max(8,width-4)))
        return max(1,len(lines))

    @classmethod
    def compact_layout(cls, definition, core, name, show_name, show_value):
        """Place captions in the closest free strip and snap the outer bounds."""
        left=math.floor(core.left()/GRID_STEP)*GRID_STEP
        right=math.ceil(core.right()/GRID_STEP)*GRID_STEP
        top=math.floor(core.top()/GRID_STEP)*GRID_STEP
        bottom=math.ceil(core.bottom()/GRID_STEP)*GRID_STEP
        rows=cls.name_rows(name,right-left) if show_name else 0
        height=rows*12
        free={"resistor":9,"capacitor":13,"polar_capacitor":13,"diode":13,
              "zener":17,"schottky":13,"thermistor":14,"buzzer":14,
              "inductor":3,"magnet_coil":0,"ldr":9}
        start=free.get(definition.symbol)
        y=core.bottom()+1
        if start is not None and not show_value:
            y=start+1
        caption=QRectF(left,y,right-left,height) if show_name else QRectF()
        value=QRectF(left,core.top()-13,right-left,12) if show_value else QRectF()
        bounds=core.united(caption).united(value)
        l=math.floor(bounds.left()/GRID_STEP)*GRID_STEP
        t=math.floor(bounds.top()/GRID_STEP)*GRID_STEP
        r=math.ceil(bounds.right()/GRID_STEP)*GRID_STEP
        b=math.ceil(bounds.bottom()/GRID_STEP)*GRID_STEP
        return QRectF(l,t,r-l,b-t),caption,value

    @staticmethod
    def _grid_bounds(left, top, right, bottom):
        # Pen strokes may straddle a grid line by less than two units.
        def lower(n):
            nearest = round(n / GRID_STEP) * GRID_STEP
            return nearest if abs(n - nearest) <= 3 else math.floor(n / GRID_STEP) * GRID_STEP
        def upper(n):
            nearest = round(n / GRID_STEP) * GRID_STEP
            return nearest if abs(n - nearest) <= 3 else math.ceil(n / GRID_STEP) * GRID_STEP
        l, t, r, b = lower(left), lower(top), upper(right), upper(bottom)
        return QRectF(l, t, max(GRID_STEP, r-l), max(GRID_STEP, b-t))

    @classmethod
    def catalog_layout(cls, definition, core, name, show_name, value):
        from app.canvas.catalog_geometry import MODEL_INK
        ink = MODEL_INK.get(definition.id)
        if ink is None:
            return cls.compact_layout(definition, core, name, show_name, bool(value))
        left, top, right, bottom = ink[:4]
        # Pin attachment points lie on grid intersections. Circle outlines can
        # extend over the boundary and are deliberately excluded from hit tests.
        for pin in definition.pins:
            left, right = min(left, pin.x), max(right, pin.x)
            top, bottom = min(top, pin.y), max(bottom, pin.y)
        model = cls._grid_bounds(left, top, right, bottom)
        x, width = model.left(), model.width()
        name_rect = value_rect = QRectF()
        # Anchor the last line to the bottom of its grid cell. A small
        # intersection with a pin or stroke is acceptable.
        if show_name:
            rows = min(3, cls.name_rows(name, width))
            height = 10 + (rows-1)*12
            # Use the remaining space in the model's last grid cell before
            # allocating another row. The last line ends on a grid edge.
            end = math.ceil((bottom + height + 1) / GRID_STEP) * GRID_STEP
            name_rect = QRectF(x, end-height, width, height)
        if value:
            rows = min(3, cls.name_rows(value, width))
            height = 10 + (rows-1)*12
            start = math.floor((top - height - 1) / GRID_STEP) * GRID_STEP
            value_rect = QRectF(x, start, width, height)
        l, t, r, b = model.left(), model.top(), model.right(), model.bottom()
        for rect in (name_rect, value_rect):
            if not rect.isEmpty():
                t, b = min(t, rect.top()), max(b, rect.bottom())
        hit = QRectF(math.floor(l/GRID_STEP)*GRID_STEP, math.floor(t/GRID_STEP)*GRID_STEP,
                     (math.ceil(r/GRID_STEP)-math.floor(l/GRID_STEP))*GRID_STEP,
                     (math.ceil(b/GRID_STEP)-math.floor(t/GRID_STEP))*GRID_STEP)
        return hit, name_rect, value_rect

    def shape(self):
        path = QPainterPath()
        path.addRect(self._hit_rect)
        return path

    def pin_positions(self):
        # Rotacja rodzica jest uwzględniona także dla końców przewodów.
        if self.definition.name in {"Kabel USB","Kostka zasilająca USB","Klawiatura USB"}: return []
        return [self.mapToScene(QPointF(pin.x, pin.y)) for pin in self.definition.pins]

    def update_labels(self):
        self.name = item_name(self.definition, self.language)
        self.display_name = getattr(self.component, "display_name", "") or self.name
        self.show_name = getattr(self.component, "show_name", True)
        self.show_value = getattr(self.component, "show_value", True)
        self.value_text = " ".join(str(s) for s in (getattr(self.component, "value", ""), getattr(self.component, "unit", "")) if s)
        # Dodatkowe pola nie są uniwersalną wartością każdego elementu.
        # Katalog/properties_dialog pokazują je tylko dla typów, które mają
        # drugi znormalizowany parametr (np. napięcie kondensatora lub kolor LED).
        props = getattr(self.component, "properties", {}) or {}
        self.extra_text = ""
        if props.get("show_voltage") and str(props.get("voltage", "")).strip():
            self.extra_text = str(props["voltage"]).strip()
        elif self.definition.symbol == "led" and props.get("show_color") and str(props.get("color", "")).strip():
            self.extra_text = color_label(props["color"], self.language)
        # Pas jest wspólny dla wartości głównej z jednostką i dodatkowego
        # parametru (np. napięcia). Usuwamy go dopiero, gdy żaden z tych
        # napisów nie jest widoczny, również gdy jego treść jest pusta.
        new_rect, self._name_rect, self._value_rect = self._layout_labels()
        if self.asset_case and self.asset_case.get('selection_rect'): new_rect=QRectF(*self.asset_case['selection_rect'])
        if new_rect != self._hit_rect:
            # Qt musi poznać zmianę obwiedni PRZED przypisaniem nowej wartości.
            # Stary pas zostaje odmalowany i znika z hit-testów; symbol,
            # pozycje pinów i podpięte przewody nie są skalowane/przesuwane.
            self.prepareGeometryChange()
            self._hit_rect = new_rect
        reference = getattr(self.component, "reference", "")
        d = self.definition
        warning = "" if d.verified else ("Wariant ogólny / sprawdź dokumentację swojego elementu." if self.language == "pl" else "Check the pinout of your exact device or board revision.")
        self.setToolTip("<b>" + escape(self.display_name) + "</b><br>" + escape(reference) + "<br>" +
                        escape(d.variant) + "<br>" + escape(d.pin_scope) + "<br>" + escape(warning) +
                        "<br>" + " · ".join(escape(f"{pin.number}: {pin.name}") for pin in d.pins))
        self.update()

    def _visible_values(self):
        values = [self.value_text.strip()] if self.show_value and self.value_text.strip() else []
        if self.show_value and self.component.properties.get('sim_voltage_mode') == 'limits':
            p = self.component.properties
            values = [f"{p.get('sim_voltage_min', '-5 V')} … {p.get('sim_voltage_max', '5 V')}"]
        if self.extra_text.strip():
            values.append(self.extra_text.strip())
        return " / ".join(values)

    def _layout_labels(self):
        """Use measured model bounds for catalog symbols and grid-snap the result."""
        core = QRectF(self._symbol_rect)
        if self.definition.symbol in {"module", "ic", "connector"}:
            # Module titles are drawn inside the body.
            hit, _, _ = self.catalog_layout(self.definition, core, "", False, "")
            if bottom_sockets(self.definition):
                hit = hit.united(socket_strip(self.definition, core))
            return hit, QRectF(), QRectF()
        return self.catalog_layout(self.definition, core, self.display_name,
                                   self.show_name, self._visible_values())

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and isinstance(value, QPointF):
            return QPointF(round(value.x()/GRID_STEP)*GRID_STEP, round(value.y()/GRID_STEP)*GRID_STEP)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            # Model synchronizuje widok dopiero przy puszczeniu myszy. Gdyby
            # aktualizować go tutaj, mouseRelease nie wykryłby przesunięcia:
            # zabrakłoby wpisu undo i podpięcia wcześniej położonego kabla.
            if self.on_position_changed:
                self.on_position_changed()
        return super().itemChange(change, value)

    @staticmethod
    def _line(p, x1, y1, x2, y2):
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    @staticmethod
    def _arrow(p, start, end, size=5):
        p.drawLine(start, end)
        angle = math.atan2(end.y()-start.y(), end.x()-start.x())
        points = [end, end-QPointF(size*math.cos(angle-.45),size*math.sin(angle-.45)),
                  end-QPointF(size*math.cos(angle+.45),size*math.sin(angle+.45))]
        p.save()
        p.setBrush(p.pen().color())
        p.drawPolygon(QPolygonF(points))
        p.restore()

    @classmethod
    def _branch_arrow(cls, painter, start, end, tail, tip, size=5):
        direction = end - start
        cls._arrow(painter, start + direction * tail, start + direction * tip, size)

    def _module(self, p):
        d, r = self.definition, self._symbol_rect
        if d.layout:
            self._catalog_package(p, d, r)
            return
        if d.name == "Enkoder Obrotowy":
            body=QRectF(-100,-40,200,60)
            p.save()
            p.setBrush(QColor(getattr(self, "paper_color", "#ffffff")))
            p.drawRect(body)
            p.restore()
            font=QFont("Arial"); font.setPixelSize(11); p.setFont(font)
            self._draw_fitted_label(p,self.display_name,body.adjusted(8,5,-8,-24),centered=True)
            for pin in d.pins:
                self._line(p,pin.x,body.bottom(),pin.x,pin.y)
                name={"COM":"COM","SW-SIG":"SW\nSIG","SW-GND":"SW\nGND"}.get(pin.name,pin.name)
                self._pin_label(p,QRectF(pin.x-17,body.bottom()-27,34,25),name,avoid_strokes=False)
                self._pin_label(p,QRectF(pin.x+3,pin.y-10,10,10),pin.number,avoid_strokes=False)
            return
        if bottom_sockets(d): r=self._symbol_rect
        top_pins = any(abs(pin.y-r.top()) < .1 for pin in d.pins)
        body = r.adjusted(20, 20 if top_pins or len(d.pins)>8 else 0, -20, -20)
        p.setBrush(QColor(getattr(self, "paper_color", "#ffffff")))
        p.drawRect(body)
        p.setBrush(Qt.BrushStyle.NoBrush)
        font = QFont("Arial")
        font.setPixelSize(10)
        p.setFont(font)
        metrics = QFontMetricsF(font)
        # Dla zdefiniowanych przez użytkownika symboli strona wynika z punktu
        # końca pinu. Nie zakładamy zawsze dwóch albo tylko dolnych pinów.
        for pin in d.pins:
            x,y = pin.x,pin.y
            if abs(x-r.left()) < .1:
                self._line(p,x,y,body.left(),y)
                text = metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,body.width()/2-12)
                self._pin_label(p, QPointF(body.left()+4,y+3), text)
            elif abs(x-r.right()) < .1:
                self._line(p,body.right(),y,x,y)
                text = metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,body.width()/2-12)
                self._pin_label(p, QPointF(body.right()-4-metrics.horizontalAdvance(text),y+3), text)
            elif y <= r.top()+.1:
                self._line(p,x,y,x,body.top())
                if len(d.pins)>64:
                    p.save()
                    p.translate(x+3,body.top()+5)
                    p.rotate(90)
                    self._pin_label(p, QPointF(0,0), metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,body.height()/2-38), base_angle=90)
                    p.restore()
                else:
                    self._pin_label(p, QRectF(x-19,body.top()+3,38,13), metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,38))
            else:
                self._line(p,x,body.bottom(),x,y)
                if len(d.pins)>64:
                    p.save()
                    p.translate(x-3,body.bottom()-5)
                    p.rotate(-90)
                    self._pin_label(p, QPointF(0,0), metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,body.height()/2-38), base_angle=-90)
                    p.restore()
                else:
                    text = metrics.elidedText(pin.name,Qt.TextElideMode.ElideRight,38)
                    self._pin_label(p, QRectF(x-19,body.bottom()-16,38,13), text)
            # Numer pinu jest przy kresce, nazwa sygnału wewnątrz korpusu.
            # ST1167 nie ma numeracji fizycznej w definicji: identyfikatory
            # CH1.RXO itp. wiążą przewody, ale na symbolu wystarcza RXO1.
            # Powtarzanie obu opisów zasłaniałoby nazwę sygnału.
            if not d.show_pin_numbers:
                continue
            if d.name.startswith("Konwerter Poziomów Logicznych"):
                continue
            p.save()
            font.setPixelSize(7)
            p.setFont(font)
            number = pin.number.rsplit(".",1)[-1]
            if not number.isdigit():
                number = str(d.pins.index(pin)+1)
            if abs(x-r.left())<.1:
                self._pin_label(p, QPointF(x+2,y-3), number)
            elif abs(x-r.right())<.1:
                fm=QFontMetricsF(font)
                self._pin_label(p, QPointF(x-2-fm.horizontalAdvance(number),y-3), number)
            else:
                self._pin_label(p, QPointF(x+3,y-4), number)
            p.restore()
            font.setPixelSize(10)
        # Tytuł nie ściera pinów: w dużym module ma osobny górny pas.
        title = self.display_name if self.show_name else ""
        if self.show_value and self.value_text and d.name != "Zasilacz laboratoryjny":
            title += ("\n" if title else "") + self.value_text
        if self.extra_text:
            title += ("\n" if title else "") + self.extra_text
        p.save()
        title_font=QFont("Arial")
        title_font.setPixelSize(11)
        p.setFont(title_font)
        if top_pins:
            # Czterostronne złącza dużych płytek pozostawiają wolny środek.
            # Górny tytuł nachodziłby tu na opisy górnego rzędu pinów.
            text_rect=QRectF(body.left()+20,body.center().y()-22,body.width()-40,44)
        elif len(d.pins)<=8:
            text_rect=QRectF(body.left()+5,body.top()+4,body.width()-10,max(15,body.height()-23))
        else:
            text_rect=QRectF(body.left()+5,body.top()+1,body.width()-10,30 if "\n" in title else 18)
        if d.name.startswith("Port USB") and len(d.pins)<=8:
            text_rect=QRectF(body.left()+5,body.top()+55,body.width()-10,32)
        # Nazwa nie może zniknąć po cichym elipsowaniu. Dobieramy mniejszą
        # czcionkę i ręcznie zawijamy tekst w obrębie korpusu modułu.
        # Tytuły modułów zachowują czytelność przy tych samych zasadach co
        # podpisy prostych symboli: 180° nie odwraca liter, a bokiem czytamy
        # od dołu do góry. Rysujemy wokół środka, więc napis nie wypływa z
        # korpusu przy zmianie orientacji.
        rotation = int(round(self.rotation())) % 360
        local_angle = 180 if rotation in (90, 180) else 0
        p.save()
        p.translate(text_rect.center())
        p.rotate(local_angle)
        self._draw_fitted_label(p, title, QRectF(-text_rect.width()/2, -text_rect.height()/2,
                                               text_rect.width(), text_rect.height()), centered=True)
        p.restore()
        p.restore()

        from app.canvas.connector_art import paint_connectors
        paint_connectors(self,p,body)

    def _catalog_package(self, p, d, r):
        """Draw package labels in dedicated lanes, keeping terminal order intact."""
        p.save()
        ink = QColor(getattr(self, "ink_color", "#163247"))
        p.setPen(QPen(ink, 1.35))
        p.setBrush(QColor(getattr(self, "paper_color", "#ffffff")))
        font = QFont("Arial")
        font.setPixelSize(10)
        p.setFont(font)
        if d.layout == "bottom_ic":
            body = r.adjusted(0, 0, 0, -20)
            p.drawRect(body)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.show_name:
                self._draw_fitted_label(p, self.display_name,
                    body.adjusted(5, 5, -5, -25), centered=True)
            for pin in d.pins:
                p.drawLine(QPointF(pin.x, body.bottom()), QPointF(pin.x, pin.y))
                self._draw_fitted_label(p, pin.name,
                    QRectF(pin.x-19, body.bottom()-18, 38, 15), centered=True)
                self._draw_fitted_label(p, pin.number,
                    QRectF(pin.x+3, body.bottom()+2, 14, 10), centered=True)
        elif d.layout == "usb":
            body = r.adjusted(0, 0, 0, -20)
            p.drawRect(body)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawLine(QPointF(body.left(), body.top()+38), QPointF(body.right(), body.top()+38))
            from app.canvas.connector_art import socket
            socket(p, QRectF(-23, body.top()+4, 46, 28), d.name.split()[-1])
            if self.show_name:
                self._draw_fitted_label(p, self.display_name,
                    QRectF(body.left()+4, body.top()+40, body.width()-8, 24), centered=True)
            for pin in d.pins:
                p.drawLine(QPointF(pin.x, body.bottom()), QPointF(pin.x, pin.y))
                self._draw_fitted_label(p, pin.name,
                    QRectF(pin.x-19, body.bottom()-18, 38, 15), centered=True)
                self._draw_fitted_label(p, pin.number,
                    QRectF(pin.x+3, body.bottom()+2, 14, 10), centered=True)
        elif d.layout in {"board", "board_external"}:
            from app.canvas.pin_numbers import board_numbers
            numbers = board_numbers(d, r) if d.name.startswith(("Arduino ", "STM32 Nucleo")) else {}
            p.drawRect(r.adjusted(20,20,-20,-20) if d.layout=="board_external" else r)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.show_name:
                self._draw_fitted_label(p, self.display_name,
                    QRectF(r.left()+100,r.center().y()-20,r.width()-200,40), centered=True)
            if "Arduino" in d.name or "Raspberry Pi" in d.name:
                from app.canvas.connector_art import socket
                kinds = ("C","HDMI","Ethernet") if "Raspberry Pi" in d.name and "Pico" not in d.name else ("B" if "Uno" in d.name or "Mega" in d.name else "Micro-B",)
                for i,kind in enumerate(kinds):
                    socket(p,QRectF(r.center().x()+(i-(len(kinds)-1)/2)*52-23,r.center().y()+28,46,28),kind)
            for pin in d.pins:
                x, y = pin.x, pin.y
                if d.layout == "board_external":
                    if x == r.left() or x == r.right():
                        sign = 1 if x == r.left() else -1
                        p.drawLine(QPointF(x,y), QPointF(x+sign*20,y))
                        box=QRectF(x+22 if sign>0 else x-92,y-8,70,16)
                        self._draw_fitted_label(p,pin.name,box,centered=True)
                        number = numbers.get(pin.number, list(d.pins).index(pin)+1)
                        self._draw_fitted_label(p,str(number),
                            QRectF(x+2 if sign>0 else x-18,y-12,16,10),centered=True)
                    else:
                        sign = 1 if y == r.top() else -1
                        p.drawLine(QPointF(x,y),QPointF(x,y+sign*20))
                        p.save(); p.translate(x,y+sign*22)
                        p.rotate(90 if sign>0 else -90)
                        self._draw_fitted_label(p,pin.name,QRectF(0,-8,68,16),centered=True)
                        p.restore()
                        p.save()
                        p.translate(x+9, y+sign*2)
                        p.rotate(90 if sign>0 else -90)
                        self._draw_fitted_label(p,str(numbers[pin.number]),QRectF(0,-8,15,8),centered=True)
                        p.restore()
                    continue
                if x == r.left() or x == r.right():
                    sign = 1 if x == r.left() else -1
                    p.drawLine(QPointF(x,y), QPointF(x+sign*16,y))
                    number = str(numbers[pin.number]) if numbers else pin.number.rsplit(".",1)[-1]
                    self._draw_fitted_label(p, number,
                        QRectF(x+1 if sign > 0 else x-15,y-11,14,9), centered=True)
                    box = QRectF(x+18 if sign > 0 else x-88, y-8, 70, 16)
                    self._draw_fitted_label(p, pin.name, box, centered=True)
                else:
                    sign = 1 if y == r.top() else -1
                    p.drawLine(QPointF(x,y), QPointF(x,y+sign*16))
                    p.save()
                    p.translate(x, y+sign*18)
                    p.rotate(90 if sign > 0 else -90)
                    self._draw_fitted_label(p, pin.name, QRectF(0,-8,68,16), centered=True)
                    p.restore()
                    p.save()
                    p.translate(x+9, y+sign*2)
                    p.rotate(90 if sign > 0 else -90)
                    number = str(numbers[pin.number]) if numbers else pin.number.rsplit(".",1)[-1]
                    self._draw_fitted_label(p, number, QRectF(0,-8,15,8), centered=True)
                    p.restore()
        elif d.symbol == "ic":
            body = r.adjusted(20,0,-20,0)
            p.drawRect(body)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.show_name:
                p.save(); p.translate(body.center()); p.rotate(-90)
                title = self.component.display_name or (d.name if self.language.startswith("pl") else self.display_name)
                self._draw_fitted_label(p,title,
                    QRectF(-body.height()/2+4,-8,body.height()-8,16),centered=True)
                p.restore()
            for pin in d.pins:
                left=pin.x<0
                edge=body.left() if left else body.right()
                p.drawLine(QPointF(pin.x,pin.y),QPointF(edge,pin.y))
                box=QRectF(edge+3 if left else edge-48,pin.y-8,45,16)
                self._draw_fitted_label(p,pin.name,box,centered=True)
                self._draw_fitted_label(p,pin.number,QRectF(pin.x+2 if left else edge+2,pin.y-11,16,9),centered=True)
        else:
            body = r.adjusted(20, 0, -20, 0)
            p.drawRect(body)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if d.name.startswith("Konwerter Poziomów Logicznych"):
                if self.show_name:
                    font = QFont("Arial"); font.setPixelSize(10); p.setFont(font)
                    p.drawText(QRectF(body.left()+36, body.top()+2, body.width()-42, 24),
                               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                               "Konwerter Poziomów\nLogicznych Iduino ST1167")
                for pin in d.pins:
                    left = pin.x < 0
                    edge = body.left() if left else body.right()
                    p.drawLine(QPointF(pin.x,pin.y), QPointF(edge,pin.y))
                    box = QRectF(edge+3 if left else edge-88,pin.y-8,85,16)
                    p.drawText(box, (Qt.AlignmentFlag.AlignLeft if left else Qt.AlignmentFlag.AlignRight)
                               | Qt.AlignmentFlag.AlignVCenter, pin.name)
                    number = list(d.pins).index(pin)+1
                    p.drawText(QRectF(pin.x if left else edge,pin.y-13,20,11),
                               Qt.AlignmentFlag.AlignCenter,str(number))
                p.restore()
                return
            vertical_title = d.name == "Transoptor 4N35"
            if self.show_name and vertical_title:
                p.save(); p.translate(body.center()); p.rotate(-90)
                self._draw_fitted_label(p, self.display_name,
                    QRectF(-body.height()/2+4,-8,body.height()-8,16), centered=True)
                p.restore()
            elif self.show_name:
                title = self.display_name
                if d.name.startswith("Moduł Przekaźnika"):
                    title = title.replace(" 1-kanałowy", "\n1-kanałowy").replace(" z optoizolacją", "\nz optoizolacją")
                    title = title.replace(" 4-kanałowy", "\n4-kanałowy")
                self._draw_fitted_label(p, title,
                    QRectF(body.left()+30, body.top()+1, body.width()-60, 34 if "\n" in title else 16), centered=True)
            for pin in d.pins:
                left = pin.x < 0
                edge = body.left() if left else body.right()
                p.drawLine(QPointF(pin.x,pin.y), QPointF(edge,pin.y))
                box = QRectF(edge+3 if left else edge-88, pin.y-8, 85, 16)
                if left:
                    self._draw_fitted_label(p, pin.name, box, centered=False)
                else:
                    p.save()
                    path = self._label_path(pin.name, box, centered=False)
                    p.translate(box.right()-path.boundingRect().right(),0)
                    p.setPen(Qt.PenStyle.NoPen); p.setBrush(ink); p.drawPath(path)
                    p.restore()
                number = QRectF(pin.x+2 if left else edge+2, pin.y-11, 16, 9)
                self._draw_fitted_label(p, pin.number.rsplit(".",1)[-1], number, centered=True)
        p.restore()

    def connector_body(self):
        if self.definition.name=="Kostka zasilająca USB": return QRectF(-30,-32,60,64)
        d,r=self.definition,self._symbol_rect
        top=any(abs(pin.y-r.top())<.1 for pin in d.pins)
        return r.adjusted(20,20 if top or len(d.pins)>8 else 0,-20,-20)

    def _device_symbol(self, p):
        """Symbole urządzeń z wewnętrznym połączeniem, nie puste pudełka.

        Geometria katalogu daje numery fizycznych pinów; tutaj rysujemy
        obwód wewnętrzny. Nie oznacza to modelu wykonywanej symulacji.
        """
        s = self.definition.symbol
        line = lambda a,b,c,d: self._line(p,a,b,c,d)
        if s == "opto":
            mirrored = self.definition.name == "Optoizolator PC817"
            if mirrored:
                p.save()
                p.scale(-1, 1)
                self._line(p, 32, -20, 40, -20)
                self._line(p, 32, 20, 40, 20)
            p.drawRect(QRectF(-20,-20,50,40))
            line(-40,-20,-20,-20); line(-20,-20,-12,-12); line(-12,-12,-12,-8)
            line(-40,20,-20,20); line(-20,20,-12,12); line(-12,12,-12,8)
            p.save(); p.translate(8,0)
            p.drawPolygon(QPolygonF([QPointF(-27,-8),QPointF(-13,-8),QPointF(-20,7)]))
            line(-28,8,-12,8)
            line(10,-10,10,10)
            line(10,-5,22,-20); line(22,-20,32,-20)
            line(10,5,22,20); line(22,20,32,20)
            p.restore()
            if self.component.properties.get("sim_beam_blocked")=="true":
                p.save(); p.setPen(QPen(QColor("#c35d5d"),2,Qt.PenStyle.DashLine))
                line(8,-9,8,10); line(2,-4,14,5); line(14,-4,2,5); p.restore()
            else:
                self._branch_arrow(p, QPointF(18,5), QPointF(30,20), .25, .75, 4)
                self._arrow(p,QPointF(-3,-8),QPointF(12,-3),3)
                self._arrow(p,QPointF(-3,1),QPointF(12,6),3)
            if mirrored:
                p.restore()
        elif s == "transformer":
            # Two mirrored windings separated by the magnetic core.
            line(-80,-40,-40,-40); line(-80,40,-40,40)
            line(40,-40,80,-40); line(40,40,80,40)
            for y in (-40,-40+80/3,-40+160/3):
                p.drawArc(QRectF(-56,y,32,80/3),-90*16,180*16)
                p.drawArc(QRectF(24,y,32,80/3),90*16,180*16)
            line(-7,-44,-7,44); line(7,-44,7,44)
        elif s == "bridge_rectifier":
            p.drawRect(QRectF(-40,-30,80,60))
            for y in (-20,20):
                line(-60,y,-40,y); line(40,y,60,y)
            p.setFont(QFont("Arial",8)); p.drawText(QRectF(-38,-26,76,52),Qt.AlignmentFlag.AlignCenter,"~   +\n~   −")
        elif s == "magnet_coil":
            # Familiar inductor symbol, scaled up so the rod magnet can pass
            # through the winding as a separate draggable scene object.
            line(-100,0,-68,0); line(68,0,100,0)
            path=QPainterPath(QPointF(-68,0))
            for i in range(4):
                x=-68+i*34
                path.cubicTo(x,-38,x+34,-38,x+34,0)
            p.drawPath(path)
        elif s in {"rf_antenna_tx","rf_antenna_rx"}:
            if s=="rf_antenna_tx":
                # Lattice broadcast tower with outward radio waves, based on
                # the ZSŁ logo silhouette.
                line(-40,60,-30,54); line(40,60,30,54)
                line(-30,54,0,-45); line(30,54,0,-45)
                for y,width in ((30,23),(5,16),(-20,8)):
                    line(-width,y,width,y)
                for (y1,w1),(y2,w2) in (((54,30),(30,23)),((30,23),(5,16)),((5,16),(-20,8)),((-20,8),(-40,2))):
                    line(-w1,y1,w2,y2); line(w1,y1,-w2,y2)
                p.drawEllipse(QPointF(0,-46),4,4)
                p.save(); p.setPen(QPen(p.pen().color(),2))
                for radius in (18,29,40):
                    p.drawArc(QRectF(-radius,-50-radius,2*radius,2*radius),-68*16,136*16)
                    p.drawArc(QRectF(-radius,-50-radius,2*radius,2*radius),112*16,136*16)
                if self.component.properties.get("sim_rf_active")=="true":
                    p.save(); p.setPen(QPen(QColor(90,175,245,65),1.5))
                    for radius in (70,120,190,280,450,650,850):
                        p.drawArc(QRectF(-radius,-50-radius,2*radius,2*radius),-68*16,136*16)
                        p.drawArc(QRectF(-radius,-50-radius,2*radius,2*radius),112*16,136*16)
                    p.restore()
                p.restore()
            else:
                # The aerial meets the crossbar directly.
                line(-20,20,-20,10); line(20,20,20,10)
                p.save(); p.setPen(QPen(p.pen().color(),1.35))
                line(-20,10,20,10)
                p.restore()
                p.save()
                for start,end,width in ((QPointF(0,10),QPointF(17,-17),3),
                                        (QPointF(17,-17),QPointF(25,-35),2),
                                        (QPointF(25,-35),QPointF(31,-50),1.5)):
                    p.setPen(QPen(p.pen().color(),width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                    p.drawLine(start,end)
                p.setPen(QPen(p.pen().color(),1.5))
                for x,y,w in ((8,-3,5),(17,-17,5),(25,-35,4)):
                    p.drawLine(QPointF(x-w/2,y+2),QPointF(x+w/2,y-2))
                p.drawEllipse(QPointF(31,-50),2,2)
                p.restore()
        elif s == "relay":
            # Cewka prostokątna i styk przełączny w stanie spoczynku.
            line(-100,-20,-50,-20); line(-50,-20,-50,-10)
            line(-100,20,-50,20); line(-50,20,-50,10)
            p.drawRect(QRectF(-70,-10,40,20))
            line(100,40,30,40); line(30,40,30,20)
            line(100,-40,60,-40); line(100,0,70,0)
            line(30,20,60,-40)
            for x,y in ((30,20),(60,-40),(70,0)):
                p.drawEllipse(QPointF(x,y),2,2)
            p.save()
            pen=QPen(p.pen()); pen.setStyle(Qt.PenStyle.DashLine); p.setPen(pen)
            line(-30,0,38,0)
            p.restore()
        elif s == "rgb":
            common_anode=any(pin.name=="A" for pin in self.definition.pins)
            for y in (-40,0,40):
                line(-80,y,-20,y)
                base,tip=(-4,-20) if common_anode else (-20,-4)
                p.drawPolygon(QPolygonF([QPointF(base,y-8),QPointF(base,y+8),QPointF(tip,y)]))
                line(tip,y-9,tip,y+9); line(-4,y,40,y)
                self._arrow(p,QPointF(-8,y-11),QPointF(3,y-22),3.5)
                self._arrow(p,QPointF(0,y-8),QPointF(11,y-19),3.5)
            line(40,-40,40,40); line(40,0,80,0)
        elif s == "motor":
            servo = len(self.definition.pins) == 3
            motor_x = 30 if servo else 0
            p.drawEllipse(QRectF(motor_x-24,-24,48,48))
            font=QFont("Arial"); font.setPixelSize(20); p.setFont(font)
            # The rotation indicator occupies the centre of the motor.
            if len(self.definition.pins)==4:
                # Uzwojenia bipolarnego silnika krokowego są odseparowane.
                for sign in (-1,1):
                    x=sign*45
                    line(sign*80,-20,x,-20); line(sign*80,20,x,20)
                    path=QPainterPath(QPointF(x,-20))
                    for y in (-20,-10,0,10):
                        path.cubicTo(x+sign*12,y,x+sign*12,y+10,x,y+10)
                    p.drawPath(path)
            elif len(self.definition.pins)==2:
                # Silnik DC ma dwa zaciski; nie rysuj elektroniki i trzech
                # pinów właściwych serwomechanizmowi.
                line(-80,0,-24,0); line(24,0,80,0)
            else:
                # Serwo zawiera elektronikę sterującą, ma zasilanie i PWM,
                # nie należy rysować zwarcia między trzema wyprowadzeniami.
                # Pins start at x=-80: this gives them exactly two 20-unit
                # grid cells before reaching the controller enclosure.
                controller=QRectF(-40,-32,30,64)
                p.drawRect(controller)
            if servo:
                centre=QPointF(motor_x,0)
                style=self.component.properties.get("sim_arm_style","single")
                angle=float(self.component.properties.get("sim_rotation",0))
                radians=math.pi/180
                if style=="wheel":
                    p.save(); p.setPen(QPen(QColor("#263541"),3)); p.setBrush(QColor("#52616b"))
                    p.drawEllipse(QRectF(motor_x-17,-17,34,34))
                    p.setPen(QPen(QColor("#24323b"),1.5)); p.setBrush(QColor("#303d46"))
                    for offset in (0,90,180,270):
                        theta=(angle+offset)*radians
                        p.drawLine(QPointF(motor_x+4*math.cos(theta),4*math.sin(theta)),QPointF(motor_x+14*math.cos(theta),14*math.sin(theta)))
                    p.setBrush(QColor("#b9c4ca")); p.drawEllipse(QPointF(motor_x,0),3,3); p.restore()
                else:
                    arms={"single":(0,),"double":(0,180),"quad":(0,90,180,270)}.get(style,(0,))
                    for offset in arms:
                        theta=(angle+offset)*radians
                        p.setPen(QPen(QColor("#313e47"),6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                        p.drawLine(centre,QPointF(centre.x()+28*math.cos(theta),centre.y()+28*math.sin(theta)))
                        p.setPen(QPen(QColor("#b7c2c9"),1)); p.setBrush(QColor("#667680"))
                        p.drawEllipse(QPointF(centre.x()+28*math.cos(theta),centre.y()+28*math.sin(theta)),3,3)
                    p.setPen(QPen(QColor("#b7c2c9"),1)); p.setBrush(QColor("#667680")); p.drawEllipse(centre,4,4)
                p.setPen(QPen(QColor(getattr(self,"ink_color","#163247")),1.35))
                for pin in self.definition.pins:
                    line(pin.x,pin.y,controller.left(),pin.y)
                line(controller.right(),0,motor_x-24,0)
                p.setPen(QPen(QColor(getattr(self,"ink_color","#163247")),1.35))
                font.setPixelSize(8); p.setFont(font)
                p.drawText(QRectF(controller.left()+2,-8,controller.width()-4,16),Qt.AlignmentFlag.AlignCenter,"CTRL")
                # Single labels sit above the longer leads. Pin numbers remain
                # available from the component tooltip, not duplicated here.
                font.setPixelSize(9); p.setFont(font)
                for pin in self.definition.pins:
                    p.drawText(QRectF(pin.x+1,pin.y-14,controller.left()-pin.x-2,12),
                               Qt.AlignmentFlag.AlignCenter,pin.name)
                self._bottom_labels(p)
                return
            angle=float(self.component.properties.get("sim_rotation",0))*math.pi/180
            wheel_x=motor_x
            p.save(); p.setPen(QPen(QColor("#263541"),2)); p.setBrush(QColor("#52616b"))
            p.drawEllipse(QRectF(wheel_x-12,-12,24,24))
            p.setPen(QPen(QColor("#24323b"),1.5)); p.setBrush(Qt.BrushStyle.NoBrush)
            for offset in (0,90,180,270):
                theta=angle+offset*math.pi/180
                p.drawLine(QPointF(wheel_x+3*math.cos(theta),3*math.sin(theta)),
                           QPointF(wheel_x+10*math.cos(theta),10*math.sin(theta)))
            p.setBrush(QColor("#b9c4ca")); p.drawEllipse(QPointF(wheel_x,0),2,2); p.restore()
        # Numery i nazwy przy wyprowadzeniach są krótkie; pełna lista znajduje
        # się też w podpowiedzi, niezależnie od widoczności nazwy elementu.
        font=QFont("Arial"); font.setPixelSize(11); p.setFont(font)
        fm=QFontMetricsF(font)
        p.setPen(QPen(QColor(getattr(self,"ink_color","#163247")),1.35))
        for pin in (() if s == "opto" else self.definition.pins):
            if s == "transformer":
                # The signal name identifies the terminal. Keep it directly
                # beside the lead, with no duplicate physical pin number.
                width = fm.horizontalAdvance(pin.name) + 2
                x = pin.x + 3 if pin.x < 0 else pin.x - width - 3
                y = pin.y + 2 if pin.y < 0 else pin.y - 15
                self._pin_label(p,QRectF(x,y,width,13),pin.name)
                continue
            if s in {"rf_antenna_tx","rf_antenna_rx"}:
                text=pin.name
                width=fm.horizontalAdvance(text)+4
                if s=="rf_antenna_rx":
                    if pin.name == "GND":
                        label=QRectF(pin.x-3,pin.y-24,width,13)
                    else:
                        label=QRectF(pin.x+1,pin.y-24,width,13)
                else:
                    label=QRectF(pin.x-width/2,pin.y-15,width,12)
                p.save(); self._pin_label(p,label,text,avoid_strokes=s!="rf_antenna_rx"); p.restore()
                continue
            text=pin.number if pin.number==pin.name else f"{pin.number} {pin.name}"
            width=fm.horizontalAdvance(text)
            # Place pin labels above or below the lead, within the symbol width.
            bounds=self._symbol_rect
            width=min(width+2,bounds.width()-4)
            x=max(bounds.left()+2,min(pin.x-width/2,bounds.right()-width-2))
            y=pin.y-14 if pin.y>bounds.center().y() else pin.y+2
            y=max(bounds.top()+1,min(y,bounds.bottom()-13))
            label=QRectF(x,y,width,12)
            self._pin_label(p,label,text)
        self._bottom_labels(p)

    def _pin_label(self, painter, position, text, base_angle=0, avoid_strokes=True):
        """Obrót napisu wokół jego środka, bez przesunięcia przypisanego pinu.

        base_angle uwzględnia pionowe podpisy górnych/dolnych rzędów dużych
        płytek. Wypadkowy tekst ma zawsze 0° albo 270° (od dołu do góry).
        """
        if not text or getattr(self, "_measuring_symbol", False):
            return
        is_rect = isinstance(position, QRectF)
        rect = QRectF(position) if is_rect else QFontMetricsF(painter.font()).boundingRect(text).translated(position)
        bounds = self._hit_rect
        # Keep labels inside the selectable area, including labels near edge
        # pins. Preserve their original position whenever it already fits.
        if not bounds.isEmpty():
            if rect.width() > bounds.width() or rect.height() > bounds.height():
                painter.save()
                self._draw_fitted_label(painter, text, bounds, centered=True)
                painter.restore()
                return
            dx = max(bounds.left()-rect.left(), min(0, bounds.right()-rect.right()))
            dy = max(bounds.top()-rect.top(), min(0, bounds.bottom()-rect.bottom()))
            if is_rect:
                position = position.translated(dx, dy)
            else:
                position = position + QPointF(dx, dy)
            rect.translate(dx, dy)
            # Try nearby positions at the original font size before fitting
            # the text into a smaller area. Labels are placed once per paint.
            occupied = getattr(self, "_painted_pin_labels", [])
            reserved = [r for r in self.label_rects() if not r.isEmpty()]
            module = self.definition.symbol in {"module", "ic", "connector"}
            mask = self._symbol_ink_mask() if avoid_strokes and not base_angle and not module else None
            candidates = [(0, 0)]
            # Search close to the terminal first. The mask includes the
            # symbol strokes and terminal circles, with a small clearance.
            step = 3
            offsets = [(dx*step, dy*step) for dx in range(-12, 13)
                       for dy in range(-12, 13) if dx or dy]
            candidates.extend(sorted(offsets, key=lambda v: (v[0]**2+v[1]**2, abs(v[0]))))
            for ox, oy in candidates:
                candidate = rect.translated(ox, oy)
                if (bounds.contains(candidate)
                    and not any(candidate.intersects(r) for r in occupied + reserved)
                    and not (mask and self._ink_intersects(mask, candidate))):
                    if is_rect:
                        position = position.translated(ox, oy)
                    else:
                        position = position + QPointF(ox, oy)
                    rect = candidate
                    break
            self._painted_pin_labels = occupied + [rect]
        painter.save()
        if (int(round(self.rotation())) + base_angle) % 360 in (90, 180):
            painter.translate(rect.center())
            painter.rotate(180)
            painter.translate(-rect.center())
        if isinstance(position, QRectF):
            self._draw_fitted_label(painter, text, position, centered=True)
        else:
            painter.drawText(position, text)
        painter.restore()

    def _symbol_ink_mask(self):
        """Rasterize the unlabelled symbol once for pin-caption placement."""
        from PySide6.QtGui import QImage
        key = (self.definition.id, self.standard, tuple(self._hit_rect.getRect()))
        cache = ComponentItem._ink_cache
        if key in cache:
            return cache[key]
        bounds = self._hit_rect.toAlignedRect().adjusted(-3,-3,3,3)
        if bounds.width() > 2000 or bounds.height() > 2000:
            return None
        scale = 2
        image = QImage(bounds.width()*scale, bounds.height()*scale, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        p.scale(scale, scale)
        p.translate(-bounds.left(), -bounds.top())
        saved_labels = getattr(self, "_painted_pin_labels", [])
        self._measuring_symbol = True
        try:
            self.paint(p, None)
        finally:
            self._measuring_symbol = False
            self._painted_pin_labels = saved_labels
            p.end()
        raw = bytes(image.constBits())
        mask = (bounds, scale, image.bytesPerLine(), raw)
        if len(cache) > 512:
            cache.clear()
        cache[key] = mask
        return mask

    @staticmethod
    def _ink_intersects(mask, rect):
        bounds, scale, stride, raw = mask
        r = rect.adjusted(-1,-1,1,1).toAlignedRect().intersected(bounds)
        if r.isEmpty():
            return False
        x0, x1 = (r.left()-bounds.left())*scale, (r.right()+1-bounds.left())*scale
        for y in range((r.top()-bounds.top())*scale, (r.bottom()+1-bounds.top())*scale):
            alpha = raw[y*stride+x0*4+3:y*stride+x1*4:4]
            if alpha.strip(b'\0'):
                return True
        return False

    _ink_cache = {}

    def _simple_symbol(self,p):
        s=self.definition.symbol
        line=lambda a,b,c,d:self._line(p,a,b,c,d)
        two_terminal=s in {"resistor","variable_resistor","capacitor","polar_capacitor","inductor","crystal","ldr","thermistor","diode","zener","schottky","led","battery","buzzer","thyristor","triac"}
        if two_terminal:
            line(-40,0,-20,0);line(20,0,40,0)
        if s in {"resistor","variable_resistor","ldr","thermistor","potentiometer"}:
            if s=="potentiometer":line(-40,0,-20,0);line(20,0,40,0)
            # Prostokąt jest wariantem europejskim; PN wdrażająca EN używa
            # tego samego rysunku, nie amerykańskiego zygzaka.
            if self.standard == "IEEE/ANSI":
                path=QPainterPath(QPointF(-20,0))
                for x,y in ((-16,-7),(-8,7),(0,-7),(8,7),(16,-7),(20,0)):
                    path.lineTo(x,y)
                p.drawPath(path)
            else:
                p.drawRect(QRectF(-20,-7,40,14))
            if s=="potentiometer":self._arrow(p,QPointF(0,-40),QPointF(0,-8))
            if s=="variable_resistor":self._arrow(p,QPointF(13,20),QPointF(-13,-20))
            if s=="thermistor":line(-15,12,15,-12);line(-15,12,-21,12)
            if s=="ldr":
                self._arrow(p,QPointF(-20,-27),QPointF(-9,-13))
                self._arrow(p,QPointF(-6,-30),QPointF(5,-16))
        elif s in {"capacitor","polar_capacitor"}:
            line(-20,0,-5,0);line(5,0,20,0)
            line(-5,-11,-5,11);line(5,-11,5,11)
            if s=="polar_capacitor":line(-16,-10,-10,-10);line(-13,-13,-13,-7)
        elif s=="inductor":
            path=QPainterPath(QPointF(-20,0))
            for i in range(4):
                x=-20+i*10
                path.cubicTo(x,-12,x+10,-12,x+10,0)
            p.drawPath(path)
        elif s=="crystal":
            line(-20,0,-12,0);line(12,0,20,0)
            line(-12,-12,-12,12);line(12,-12,12,12)
            p.drawRect(QRectF(-7,-11,14,22))
        elif s in {"diode","zener","schottky","led","thyristor"}:
            line(-20,0,-10,0);line(10,0,20,0)
            p.drawPolygon(QPolygonF([QPointF(-10,-10),QPointF(-10,10),QPointF(10,0)]))
            line(10,-11,10,11)
            if s=="zener":line(10,-11,15,-15);line(10,11,5,15)
            if s=="schottky":line(10,-11,15,-11);line(15,-11,15,-6);line(10,11,5,11);line(5,11,5,6)
            if s=="led":
                self._arrow(p,QPointF(0,-13),QPointF(12,-27))
                self._arrow(p,QPointF(10,-8),QPointF(23,-23))
            if s=="thyristor":line(10,7,0,20);line(0,20,0,40)
        elif s=="triac":
            p.drawPolygon(QPolygonF([QPointF(-13,-13),QPointF(-13,0),QPointF(11,-7)]))
            p.drawPolygon(QPolygonF([QPointF(13,0),QPointF(13,13),QPointF(-11,7)]))
            line(-13,-13,-13,13);line(13,-13,13,13)
            line(-20,0,-13,0);line(13,0,20,0);line(0,40,0,20);line(0,20,-13,10)
        elif s in {"npn","pnp"}:
            line(-40,0,-10,0);line(-10,-13,-10,13)
            line(-10,-7,15,-20);line(15,-20,40,-20)
            line(-10,7,15,20);line(15,20,40,20)
            if s == "npn":
                self._branch_arrow(p, QPointF(-10,7), QPointF(15,20), .25, .75, 6)
            else:
                # The upper branch is the emitter in the PNP symbol.
                self._branch_arrow(p, QPointF(-10,-7), QPointF(15,-20), .65, .15, 6)
        elif s in {"nmos","pmos"}:
            line(-40,0,-14,0);line(-14,-14,-14,14)
            for y in (-12,-2,8):line(-8,y,-8,y+5)
            line(-8,-10,12,-10);line(12,-10,12,-20);line(12,-20,40,-20)
            line(-8,10,12,10);line(12,10,12,20);line(12,20,40,20)
            line(-8,0,12,0);line(12,0,12,20)
            a,b=QPointF(1,0),QPointF(-8,0)
            self._arrow(p,a,b) if s=="nmos" else self._arrow(p,b,a)
        elif s=="battery":
            line(-20,0,-7,0);line(7,0,20,0)
            line(-7,-16,-7,16);line(7,-8,7,8)
            line(-18,-22,-10,-22);line(-14,-26,-14,-18)
        elif s in {"lamp", "ac_source"}:
            line(-40,0,-16,0);line(16,0,40,0)
            p.drawEllipse(QRectF(-16,-16,32,32))
            if s == "lamp":
                line(-11,-11,11,11);line(-11,11,11,-11)
            else:
                path=QPainterPath(QPointF(-11,0))
                path.cubicTo(-7,-16,-4,-16,0,0)
                path.cubicTo(4,16,7,16,11,0)
                p.drawPath(path)
        elif s=="spst":
            line(-40,0,-20,0);line(20,0,40,0)
            closed = self.component.properties.get("sim_closed", "false") == "true"
            line(-20,0,20,0 if closed else -15)
            p.drawEllipse(QPointF(-20,0),2,2);p.drawEllipse(QPointF(20,0),2,2)
        elif s=="ground":
            line(0,-20,0,0);line(-13,0,13,0);line(-8,5,8,5);line(-3,10,3,10)
        elif s=="power":
            line(0,20,0,-7);line(-10,-7,10,-7)
        elif s=="switch":
            line(-40,0,-20,0);line(20,0,40,0)
            line(-40,20,-30,20);line(-30,20,-30,0)
            line(40,20,30,20);line(30,20,30,0)
            pressed=self.component.properties.get("sim_closed","false")=="true"
            level=0 if pressed else -10
            line(-20,level,20,level);line(0,level,0,level-10)
            p.drawEllipse(QPointF(-20,0),2,2);p.drawEllipse(QPointF(20,0),2,2)
        elif s=="spdt":
            selected=self.component.properties.get("sim_closed","false")=="true"
            line(-40,0,-20,0);line(-20,0,15,16 if selected else -16)
            line(20,-20,40,-20);line(20,20,40,20)
            p.drawEllipse(QPointF(20,-20),2,2);p.drawEllipse(QPointF(20,20),2,2)
        elif s=="buzzer":
            line(-20,0,-12,0);line(12,0,20,0)
            p.drawEllipse(QRectF(-12,-12,24,24));line(-5,-6,-5,6);line(-5,-6,5,-10);line(-5,6,5,10);line(5,-10,5,10)
        else:
            self._module(p)

    def _logic_gate(self, p):
        """Normowany symbol pojedynczej bramki (ANSI/IEC uproszczony).

        Bramka jest elementem schematowym, a nie prostokątnym modułem.
        Katalog podaje rzeczywiste punkty A/B/Y, a poniższy obrys opisuje
        funkcję logiczną bez wykonywania jakiejkolwiek symulacji.
        """
        kind = self.definition.symbol.removeprefix("gate_")
        p.save()
        p.scale(.5, .5)
        pen = QPen(p.pen())
        pen.setWidthF(2.7)
        p.setPen(pen)
        line = lambda a,b,c,d: self._line(p,a,b,c,d)
        if self.standard != "IEEE/ANSI":
            p.restore()
            p.drawRect(QRectF(-12,-12,24,24))
            symbol={"and":"&","nand":"&","or":"≥1","nor":"≥1","xor":"=1","xnor":"=1","not":"1"}[kind]
            font=QFont("Arial"); font.setPixelSize(12); p.setFont(font)
            p.drawText(QRectF(-11,-11,22,22),Qt.AlignmentFlag.AlignCenter,symbol)
            if kind=="not":
                self._line(p,-20,0,-12,0)
            else:
                for y in (-20,20):
                    inner=-8 if y<0 else 8
                    self._line(p,-20,y,-16,y)
                    self._line(p,-16,y,-16,inner)
                    self._line(p,-16,inner,-12,inner)
            if kind in {"not","nand","nor","xnor"}:
                p.drawEllipse(QPointF(15,0),3,3); self._line(p,18,0,20,0)
            else:
                self._line(p,12,0,20,0)
            self._bottom_labels(p)
            return
        if kind == "not":
            p.drawPolygon(QPolygonF([QPointF(-24,-24), QPointF(-24,24), QPointF(24,0)]))
            p.drawEllipse(QPointF(29,0), 5, 5)
            line(-40,0,-24,0); line(34,0,40,0)
        elif kind in {"and", "nand"}:
            path = QPainterPath(QPointF(-28,-25))
            path.lineTo(0,-25)
            path.cubicTo(34,-25,34,25,0,25)
            path.lineTo(-28,25); path.closeSubpath(); p.drawPath(path)
            line(-40,-20,-28,-20); line(-40,20,-28,20)
            if kind == "nand":
                p.drawEllipse(QPointF(30.5,0),5,5)
                line(35.5,0,40,0)
            else:
                line(25.5,0,40,0)
        elif kind in {"or", "nor", "xor", "xnor"}:
            if kind in {"xor", "xnor"}:
                extra = QPainterPath(QPointF(-34,-25))
                extra.cubicTo(-18,-7,-18,7,-34,25)
                p.drawPath(extra)
            path = QPainterPath(QPointF(-28,-25))
            path.cubicTo(-8,-20,4,-15,30,0)
            path.cubicTo(4,15,-8,20,-28,25)
            path.cubicTo(-12,7,-12,-7,-28,-25)
            p.drawPath(path)
            line(-40,-20,-25,-20); line(-40,20,-25,20)
            if kind in {"nor", "xnor"}:
                p.drawEllipse(QPointF(35,0),5,5)
            else:
                line(30,0,40,0)
        else:
            self._module(p)
        p.restore()
        if kind != "not":
            # Końce wejść zostają na pełnej kratce, nie na półkratkach
            # powstałych przy skalowaniu samego rysunku bramki.
            self._line(p, -20, -20, -20, -10)
            self._line(p, -20, 20, -20, 10)
        self._bottom_labels(p)

    @staticmethod
    def _wrap_line(text, metrics, max_width):
        """Zawija także pojedyncze, długie słowa bez obcinania tekstu."""
        text = str(text)
        if not text:
            return [""]
        words = text.split()
        if not words:
            return [""]
        lines, current = [], ""
        for word in words:
            candidate = word if not current else current + " " + word
            if current and metrics.horizontalAdvance(candidate) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
            # Nazwy katalogowe typu ``SeeedStudio...`` nie mają spacji.
            # Dzielimy je znak po znaku, aż każda część zmieści się w polu.
            part = ""
            for char in word:
                if part and metrics.horizontalAdvance(part + char) > max_width:
                    lines.append(part)
                    part = char
                else:
                    part += char
            current = part
        if current:
            lines.append(current)
        return lines or [""]

    @classmethod
    def _fit_wrapped_text(cls, text, max_width, max_height, max_lines=4, start_size=11):
        """Zwraca czcionkę i pełne linie, nigdy nie używa ``...``."""
        text = str(text or "").strip()
        if not text:
            return QFont("Arial"), []
        # Jeżeli nazwa nie mieści się przy normalnym rozmiarze, od razu
        # planujemy 2–3 linie. Samo zmniejszanie fontu mogłoby ponownie
        # zmieścić ją w jednej, bardzo drobnej linii (wbrew ustawieniu).
        initial_font = QFont("Arial")
        initial_font.setPixelSize(start_size)
        initial_width = QFontMetricsF(initial_font).horizontalAdvance(text)
        if "\n" not in text and initial_width > max_width:
            count = min(max_lines, 2 if initial_width <= max_width*2 else 3)
            words = text.split()
            if len(words) >= count:
                sections = []
                for remaining in range(count, 1, -1):
                    target = len(" ".join(words)) / remaining
                    split = min(range(1, len(words)-remaining+2),
                                key=lambda index: abs(len(" ".join(words[:index]))-target))
                    sections.append(" ".join(words[:split]))
                    words = words[split:]
                text = "\n".join(sections + [" ".join(words)])
        for size in range(start_size, 3, -1):
            font = QFont("Arial")
            font.setPixelSize(size)
            metrics = QFontMetricsF(font)
            lines = []
            for raw in text.splitlines() or [""]:
                lines.extend(cls._wrap_line(raw, metrics, max(8, max_width)))
            line_height = max(1.0, metrics.height())
            if len(lines) <= max_lines and len(lines) * line_height <= max_height + 1:
                return font, lines
        # Bardzo długi wpis też zachowujemy w całości w maksymalnie trzech
        # liniach. Poszerzamy wirtualny wiersz, po czym renderer skaluje
        # komplet glifów do docelowego pola. Nigdy nie malujemy poza obrysem.
        font = QFont("Arial")
        font.setPixelSize(3)
        metrics = QFontMetricsF(font)
        width = max(8, max_width)
        flat = " ".join(text.split())
        lines = cls._wrap_line(flat, metrics, width)
        while len(lines) > max_lines:
            width *= 1.25
            lines = cls._wrap_line(flat, metrics, width)
        return font, lines

    @classmethod
    def _label_path(cls, text, rect, centered=False, align_top=False):
        """Zamknięty w polu tekst wektorowy, identyczny dla ekranu i PDF."""
        font, lines = cls._fit_wrapped_text(text, rect.width(), rect.height(), max_lines=3)
        metrics = QFontMetricsF(font)
        path = QPainterPath()
        for index, line in enumerate(lines):
            glyphs = QPainterPath()
            glyphs.addText(0, 0, font, line)
            glyphs.translate(-glyphs.boundingRect().left(), index * metrics.height())
            path.addPath(glyphs)
        bounds = path.boundingRect()
        if bounds.isEmpty():
            return path
        from PySide6.QtGui import QTransform
        scale = min(1.0, rect.width()/bounds.width(), rect.height()/bounds.height())
        path = QTransform.fromScale(scale, scale).map(path)
        bounds = path.boundingRect()
        if centered:
            path.translate(rect.center() - bounds.center())
        elif align_top:
            path.translate(rect.left()-bounds.left(), rect.top()-bounds.top())
        else:
            path.translate(rect.left()-bounds.left(), rect.bottom()-bounds.bottom())
        return path

    @classmethod
    def _draw_fitted_label(cls, painter, text, rect, centered=False, align_top=False):
        painter.save()
        ink = painter.pen().color()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        painter.drawPath(cls._label_path(text, rect, centered, align_top))
        painter.restore()

    def label_rects(self):
        """Pasy tekstu nie przecinają symbolu, także po jego obrocie."""
        return self._name_rect, self._value_rect

    def _bottom_labels(self, p):
        if getattr(self, "_measuring_symbol", False) or getattr(self, "_omit_captions", False):
            return
        p.save()
        p.setPen(QColor(getattr(self,"ink_color","#163247")))
        name_rect, value_rect = self.label_rects()
        for text, rect, align_top in ((self.display_name if self.show_name else "", name_rect, False),
                                      (self._visible_values(), value_rect, True)):
            if not text or rect.isEmpty():
                continue
            p.save()
            # Obracamy w obrębie własnego pasa, nigdy przez środek symbolu.
            # Zapobiega to kolizjom tekstu z niesymetrycznym np. przyciskiem.
            p.translate(rect.center())
            if int(round(self.rotation())) % 360 in (90, 180):
                p.rotate(180)
            local = QRectF(-rect.width()/2, -rect.height()/2, rect.width(), rect.height())
            self._draw_fitted_label(p, text, local, align_top=align_top)
            p.restore()
        p.restore()

    def paint(self,painter,option,widget=None):
        self._painted_pin_labels = []
        painter.save()
        color=QColor(getattr(self, "ink_color", "#163247"))
        painter.setPen(QPen(color,1.35,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.asset_case:
            painter.setBrush(QColor(getattr(self,'paper_color','white')))
            from app.canvas.case_shapes import outline
            body,strokes=outline(self.asset_case['shapes']); painter.drawPath(body)
            painter.setBrush(Qt.BrushStyle.NoBrush); painter.drawPath(strokes)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawText(self._symbol_rect.adjusted(8,8,-8,-8),Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignHCenter,self.display_name)
            font=painter.font(); font.setPixelSize(10); painter.setFont(font)
            for pin in self.definition.pins:
                point=QPointF(pin.x,pin.y)
                from app.canvas.case_shapes import pin_root
                inside=pin_root(self.asset_case['shapes'],point)
                painter.drawLine(inside,point)
                label=pin.number+(' '+pin.name if self.asset_case.get('show_pin_names',False) else '')
                self._pin_label(painter,QPointF(pin.x+4,pin.y-4),label)
            for region in self.asset_case.get('regions',[]):
                painter.drawEllipse(QRectF(*region['rect'])) if region['kind']=='light' else painter.drawRect(QRectF(*region['rect']))
        elif self.definition.symbol in {"logic_input", "logic_output"}:
            live_logic = hasattr(self, "logic_label")
            painter.drawRect(QRectF(-20,-20,40,40))
            if self.definition.symbol == "logic_input":
                painter.drawLine(QPointF(20,0),QPointF(40,0))
            else:
                painter.drawLine(QPointF(-40,0),QPointF(-20,0))
            painter.save()
            if live_logic:
                font = painter.font(); font.setPixelSize(28); font.setBold(True)
                painter.setFont(font)
                if self.logic_label == "1": painter.setPen(QColor("#ffffff"))
            if int(round(self.rotation())) % 360 in (90,180): painter.rotate(180)
            painter.drawText(QRectF(-20,-20,40,40), Qt.AlignmentFlag.AlignCenter,
                             getattr(self, "logic_label", "IN" if self.definition.symbol == "logic_input" else "OUT"))
            painter.restore()
            self._bottom_labels(painter)
        elif self.definition.name == 'Karta RFID':
            body=self.symbol_rect(self.definition).adjusted(3,3,-3,-3)
            painter.setPen(QPen(QColor('#c6cbd0'),2)); painter.setBrush(QColor('#e5e8e8'))
            painter.drawRoundedRect(body,9,9)
            painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor('#263d50'))
            painter.drawRoundedRect(QRectF(body.left()+2,body.top()+3,body.width()-4,18),6,6)
            painter.setPen(QPen(QColor('#aab8c4'),1)); painter.setBrush(Qt.BrushStyle.NoBrush)
            for inset in (7,11,15):
                painter.drawRoundedRect(body.adjusted(inset,inset,-inset,-inset),7,7)
            label_x=body.left()+21+34+7
            label_width=max(0.0,body.right()-label_x-5)
            id_rect=QRectF(label_x,body.top()+24,label_width,16)
            rfid_rect=QRectF(label_x,id_rect.bottom(),label_width,18)
            # Move only the chip: its 24-unit height matches the visible glyph
            # bounds of both rows; the text rows themselves stay in place.
            chip=QRectF(body.left()+21,body.top()+29,34,24)
            painter.setPen(QPen(QColor('#83692d'),1)); painter.setBrush(QColor('#dfc36f'))
            painter.drawRoundedRect(chip,4,4)
            painter.drawLine(QPointF(chip.center().x(),chip.top()),QPointF(chip.center().x(),chip.bottom()))
            painter.drawLine(QPointF(chip.left(),chip.center().y()),QPointF(chip.right(),chip.center().y()))
            # Keep both labels grouped immediately to the chip's right.
            painter.setPen(QColor('#243747'))
            font=painter.font(); font.setPixelSize(9); font.setBold(False); painter.setFont(font)
            painter.drawText(id_rect,Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,
                str(self.component.properties.get('rfid_id','A1B2C3D4')))
            font.setPixelSize(11); font.setBold(True); painter.setFont(font)
            painter.drawText(rfid_rect,
                Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,'RFID')
            painter.setPen(QPen(QColor('#254151'),2)); painter.setBrush(Qt.BrushStyle.NoBrush)
            for radius in (5,9,13):
                painter.drawArc(QRectF(body.right()-30-radius,body.center().y()-radius,2*radius,2*radius),-55*16,110*16)
            self._bottom_labels(painter)
        elif self.definition.symbol == "dip_switch":
            bits=max(1,len(self.definition.pins)//2)
            mask=int(self.component.properties.get("sim_mask","0"))
            body=QRectF(-20,min(pin.y for pin in self.definition.pins)-10,40,bits*20)
            painter.setPen(QPen(QColor(getattr(self,"ink_color","#163247")),1.35))
            painter.setBrush(QColor(getattr(self,"paper_color","white")))
            painter.drawRect(body)
            step=body.height()/max(1,bits)
            for pin in self.definition.pins:
                edge=body.left() if pin.x<0 else body.right()
                painter.drawLine(QPointF(edge,pin.y),QPointF(pin.x,pin.y))
            painter.save(); painter.translate(body.left()+1,body.center().y()); painter.rotate(-90)
            painter.setPen(QColor(getattr(self,"ink_color","#163247")))
            font=painter.font(); font.setPixelSize(12); font.setBold(True); painter.setFont(font)
            painter.drawText(QRectF(-body.height()/2,0,body.height(),14),Qt.AlignmentFlag.AlignCenter,"OPEN")
            painter.restore()
            for index in range(bits):
                y=body.top()+step*(index+.5)
                on=bool(mask & (1<<index))
                slot=QRectF(body.right()-19,y-4,17,8)
                painter.setPen(QPen(QColor(getattr(self,"ink_color","#163247")),1.35))
                painter.setBrush(QColor(getattr(self,"paper_color","white")))
                painter.drawRect(slot)
                slider_x=slot.left()+1 if on else slot.right()-7
                painter.setBrush(QColor(getattr(self,"ink_color","#163247")))
                painter.drawRect(QRectF(slider_x,y-3,6,6))
            self._bottom_labels(painter)
        elif self.definition.name == "Fotodioda":
            self._simple_symbol(painter)
            self._arrow(painter,QPointF(-20,-27),QPointF(-9,-13))
            self._arrow(painter,QPointF(-6,-30),QPointF(5,-16))
            self._bottom_labels(painter)
        elif self.definition.name == "Fototranzystor NPN":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(-10,-13),QPointF(-10,13))
            painter.drawLine(QPointF(-10,-7),QPointF(15,-20)); painter.drawLine(QPointF(15,-20),QPointF(40,-20))
            painter.drawLine(QPointF(-10,7),QPointF(15,20)); painter.drawLine(QPointF(15,20),QPointF(40,20))
            self._branch_arrow(painter, QPointF(-10,7), QPointF(15,20), .25, .75, 6)
            self._arrow(painter,QPointF(-40,-32),QPointF(-20,-12))
            self._arrow(painter,QPointF(-40,-16),QPointF(-20,4))
            self._bottom_labels(painter)
        elif self.definition.symbol == "magnet":
            # Small enamelled bar magnet with contrasting, clearly marked poles.
            body=QRectF(-34,-15,68,30)
            painter.setPen(QPen(QColor("#17232c"),2)); painter.setBrush(QColor("#cf514d"))
            painter.drawRoundedRect(body,8,8)
            painter.save(); painter.setClipRect(QRectF(0,-16,35,32))
            painter.setBrush(QColor("#4e8ac2")); painter.drawRoundedRect(body,8,8); painter.restore()
            painter.setPen(QPen(QColor("#263440"),1)); painter.drawLine(QPointF(0,-11),QPointF(0,11))
            painter.setPen(QColor("#f3f6f8")); font=painter.font(); font.setPixelSize(11); font.setBold(True); painter.setFont(font)
            painter.drawText(QRectF(-31,-10,28,20),Qt.AlignmentFlag.AlignCenter,"N")
            painter.drawText(QRectF(3,-10,28,20),Qt.AlignmentFlag.AlignCenter,"S")
            self._bottom_labels(painter)
        elif self.definition.name == 'Zapałka':
            lit=self.component.properties.get('sim_lit')=='true'
            shaft_start=QPointF(-43,14); shaft_end=QPointF(37,-12)
            painter.setPen(QPen(QColor('#684426'),9,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            painter.drawLine(shaft_start,shaft_end)
            painter.setPen(QPen(QColor('#c28a4c'),5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            painter.drawLine(shaft_start,shaft_end)
            painter.setPen(QPen(QColor('#56332c'),1)); painter.setBrush(QColor('#ba3e32'))
            painter.drawEllipse(QPointF(42,-14),8,6)
            if lit:
                painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor(255,115,35,80))
                painter.drawEllipse(QPointF(48,-18),19,17)
                painter.setBrush(QColor('#ff8a27'))
                painter.drawPolygon(QPolygonF([QPointF(39,-17),QPointF(43,-32),QPointF(49,-25),QPointF(54,-37),QPointF(57,-20),QPointF(51,-10),QPointF(43,-11)]))
                painter.setBrush(QColor('#ffe28a'))
                painter.drawPolygon(QPolygonF([QPointF(46,-17),QPointF(49,-27),QPointF(53,-18),QPointF(50,-13)]))
            self._bottom_labels(painter)
        elif self.definition.symbol == 'ultrasonic_target':
            body=QRectF(-52,-30,104,60)
            painter.setPen(QPen(QColor('#4f5962'),2)); painter.setBrush(QColor('#b5bdc3'))
            painter.drawRoundedRect(body,4,4)
            painter.setPen(QPen(QColor('#77838b'),1)); painter.setBrush(QColor('#dbe0e3'))
            painter.drawRoundedRect(body.adjusted(7,7,-7,-7),2,2)
            for x in range(-32,33,16): painter.drawLine(QPointF(x,-20),QPointF(x,20))
            painter.setPen(QColor('#36424a')); font=painter.font(); font.setPixelSize(9); painter.setFont(font)
            painter.drawText(QRectF(-48,31,96,14),Qt.AlignmentFlag.AlignCenter,'HC-SR04 target')
            self._bottom_labels(painter)
        elif self.definition.symbol == 'motion_target':
            # Neutral, instantly recognizable person silhouette used as a
            # movable heat/motion source in the simulation sandbox.
            painter.setPen(QPen(QColor('#263b4b'),2)); painter.setBrush(QColor('#dfb783'))
            painter.drawEllipse(QPointF(0,-39),13,13)
            painter.setPen(QPen(QColor('#233e52'),2)); painter.setBrush(QColor('#397aa2'))
            painter.drawRoundedRect(QRectF(-17,-24,34,43),8,8)
            painter.setPen(QPen(QColor('#263b4b'),7,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(-9,17),QPointF(-13,48)); painter.drawLine(QPointF(9,17),QPointF(13,48))
            painter.setPen(QPen(QColor('#dfb783'),6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(-15,-15),QPointF(-29,7)); painter.drawLine(QPointF(15,-15),QPointF(29,7))
            self._bottom_labels(painter)
        elif self.definition.symbol == 'ir_remote':
            body=QRectF(-29,-69,58,138)
            painter.setPen(QPen(QColor('#080d12'),2)); painter.setBrush(QColor('#252b31'))
            painter.drawRoundedRect(body,15,15)
            painter.setPen(QPen(QColor('#424b54'),1)); painter.setBrush(QColor('#0d1217'))
            painter.drawRoundedRect(QRectF(-21,-61,42,20),7,7)
            painter.setBrush(QColor('#c34a45')); painter.drawEllipse(QPointF(0,-51),5,5)
            painter.setBrush(QColor('#56636e'))
            for row in range(4):
                for col in range(3): painter.drawRoundedRect(QRectF(-18+col*13,-32+row*20,10,12),4,4)
            painter.setPen(QColor('#c6d5df')); font=painter.font(); font.setPixelSize(8); painter.setFont(font)
            painter.drawText(QRectF(-25,52,50,12),Qt.AlignmentFlag.AlignCenter,'IR')
            self._bottom_labels(painter)
        elif self.definition.name in CABLE_NAMES:
            props=self.component.properties; prefix='usb_' if self.definition.name=='Kabel USB' else 'jumper_'
            a,b=self.cable_points()
            path=QPainterPath(a); path.cubicTo(a+QPointF(0,80),b+QPointF(0,80),b)
            painter.save(); painter.setPen(QPen(color,5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap)); painter.drawPath(path); painter.restore()
            from app.canvas.connector_art import socket
            for point,side,default in ((a,'a','A'),(b,'b','C')):
                painter.save(); painter.translate(point); x=0
                painter.drawRoundedRect(QRectF(x-15,-15,30,30),4,4)
                if prefix=='usb_': socket(painter,QRectF(x-23,-25,46,28),self.component.properties.get("sim_usb_"+side+"_type",default))
                else:
                    from app.simulation.jumper import GENDERS
                    gender=GENDERS[self.component.library_id][0 if side=='a' else 1]
                    from app.canvas.connector_art import jumper_contact
                    jumper_contact(painter,QPointF(0,-28),gender)
                painter.restore()
            self._bottom_labels(painter)
        elif self.definition.name=="Klawiatura USB":
            body=self.connector_body(); painter.setBrush(QColor(getattr(self,"paper_color","#ffffff")))
            painter.drawRoundedRect(body,6,6)
            for row in range(4):
                for col in range(10 if row<3 else 5):
                    painter.drawRoundedRect(QRectF(body.left()+7+col*(body.width()-14)/10,body.top()+6+row*13,(body.width()-18)/10,10),1,1)
            painter.drawText(body.adjusted(5,60,-5,-3),Qt.AlignmentFlag.AlignCenter,self.display_name)
            from app.canvas.connector_art import paint_connectors
            paint_connectors(self,painter,body)
        elif self.definition.symbol == "multi_switch":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            self._line(painter,-60,0,-25,0)
            selected=int(self.component.properties.get("sim_position","1"))
            if selected==0 and self.component.properties.get('sim_allow_off','true')=='false': selected=1
            for pin in self.definition.pins[1:]:
                self._line(painter,25,pin.y,60,pin.y)
                painter.drawEllipse(QPointF(25,pin.y),3,3)
                self._pin_label(painter,QRectF(36,pin.y-16,20,14),pin.name)
            destination=next((p for p in self.definition.pins if p.name==str(selected)),None)
            self._line(painter,-25,0,20 if destination else 0,destination.y if destination else -25)
            self._bottom_labels(painter)
        elif self.definition.name == "Kostka zasilająca USB":
            painter.setBrush(QColor(getattr(self,"paper_color","#ffffff")))
            painter.drawRoundedRect(QRectF(-30,-32,60,64),8,8)
            self._line(painter,-18,-32,-18,-49); self._line(painter,18,-32,18,-49)
            from app.canvas.connector_art import socket
            from app.canvas.connector_art import socket_regions
            for kind,rect in socket_regions(self,self.connector_body()): socket(painter,rect,kind)
            self._bottom_labels(painter)
        elif self.definition.symbol == "breadboard":
            painter.setBrush(Qt.BrushStyle.NoBrush); painter.drawRoundedRect(QRectF(-220,-140,440,280),8,8)
            painter.drawLine(QPointF(0,-125),QPointF(0,105))
            for pin in self.definition.pins: painter.drawRect(QRectF(pin.x-4,pin.y-4,8,8))
            font=QFont(painter.font()); font.setPixelSize(9); painter.save(); painter.setFont(font)
            for column,x in zip('ABCDEFGHIJ',[-140,-120,-100,-80,-60,60,80,100,120,140]): painter.drawText(QRectF(x-7,-122,14,12),Qt.AlignmentFlag.AlignCenter,column)
            for row in range(10): painter.drawText(QRectF(-16,-107+row*20,32,14),Qt.AlignmentFlag.AlignCenter,str(row+1))
            painter.restore()
            self._bottom_labels(painter)
        elif self.definition.symbol == "goldpin":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(-5,-15,30,30))
            # RC1: thick monochrome male pin or hollow female socket, attached
            # to the offset square. Cable housings are painted separately.
            if self.definition.name=='Goldpin żeński':
                painter.drawRect(QRectF(-40,-5,35,10))
            else:
                painter.save(); painter.setPen(QPen(color,8,Qt.PenStyle.SolidLine,Qt.PenCapStyle.FlatCap))
                painter.drawLine(QPointF(-40,0),QPointF(-5,0)); painter.restore()
            self._line(painter,25,0,40,0)
            self._bottom_labels(painter)
        elif self.definition.symbol == "meter":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0,0),20,20)
            self._line(painter,-40,0,-20,0); self._line(painter,20,0,40,0)
            letter={"Woltomierz":"V","Amperomierz":"A","Omomierz":"Ω","Tester ciągłości":"•","Oscyloskop":"~"}.get(self.definition.name,"?")
            painter.drawText(QRectF(-20,-20,40,40),Qt.AlignmentFlag.AlignCenter,letter)
            self._bottom_labels(painter)
        elif self.definition.symbol.startswith("gate_"):
            self._logic_gate(painter)
        elif self.definition.symbol in {"relay","rgb","motor","opto","transformer","magnet_coil","rf_antenna_tx","rf_antenna_rx","bridge_rectifier"}:
            self._device_symbol(painter)
        elif self.definition.symbol in {"module","ic","connector"}:
            self._module(painter)
        else:
            self._simple_symbol(painter)
            self._bottom_labels(painter)
        # Niezajęty pin to drobny pusty okrąg. Duże zielone węzły należą do
        # przewodów i nie mogą mylić się z samym elektrycznym wyprowadzeniem.
        painter.setPen(QPen(color,1.35,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        painter.setBrush(QColor(getattr(self, "paper_color", "white")))
        for pin in (() if self.definition.name in CABLE_NAMES or self.definition.name in {"Kostka zasilająca USB","Klawiatura USB"} else self.definition.pins[1:] if self.definition.symbol=='goldpin' else self.definition.pins):
            painter.drawEllipse(QPointF(pin.x,pin.y),1.6,1.6)
        if self.isSelected() and not getattr(self, "_measuring_symbol", False):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#168bd2"),1,Qt.PenStyle.DashLine))
            painter.drawRect(self._hit_rect)
        painter.restore()
