import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from app.libraries.built_in import get_definition
from app.simulation.engine import Circuit
from app.simulation.python_board import PythonBoard
from app.core.models import Sheet
from test_simulation import component, wire


class Alfa11Tests(unittest.TestCase):
    def test_generator_without_battery(self):
        coil=component("Cewka Prądotwórcza",200,200,"12","H")
        lamp=component("Żarówka",400,300,"3","W",sim_rated_voltage="12 V")
        circuit=Circuit(Sheet(components=[coil,lamp],wires=[
            wire(coil,0,lamp,0),wire(coil,1,lamp,1)]))
        device=next(d for d in circuit.devices if d.component.id==coil.id)
        device.parameters["sim_induced_voltage"]=6.0
        result=circuit.step(.001)
        self.assertGreater(abs(result.currents[lamp.id]),0)
        self.assertGreater(result.brightness[lamp.id],0)
        device.parameters["sim_induced_voltage"]=0
        self.assertAlmostEqual(circuit.step(.001).currents[lamp.id],0,places=8)

    def test_gpio_edge_callback_and_flag(self):
        board=get_definition(component("Raspberry Pi 5",0,0).library_id)
        script=PythonBoard("""import RPi.GPIO as GPIO
GPIO.setmode(GPIO.BCM)
GPIO.setup(12, GPIO.IN)
GPIO.setup(13, GPIO.OUT)
def changed(channel):
    GPIO.output(13, GPIO.HIGH)
GPIO.add_event_detect(12, GPIO.RISING, callback=changed, bouncetime=20)
""",board)
        script.advance(.001,{"GPIO12":False})
        state=script.advance(.001,{"GPIO12":True})
        self.assertEqual(state["GPIO13"],1)
        self.assertIn("GPIO12",script.edge_flags)
        self.assertFalse(script.advance(.001,{"GPIO12":True}) is None)

    def test_micropython_pin_irq_and_pwm(self):
        board=get_definition(component("Raspberry Pi Pico",0,0).library_id)
        script=PythonBoard("""from machine import Pin, PWM
from time import sleep_ms
pin=Pin(2, Pin.IN)
out=Pin(3, Pin.OUT)
def changed(channel):
    out.on()
pin.irq(handler=changed, trigger=Pin.IRQ_RISING)
""",board)
        script.advance(.001,{"GP2":False})
        self.assertEqual(script.advance(.001,{"GP2":True})["GP3"],1)

    def test_panel_options_and_grid_placement(self):
        from PySide6.QtWidgets import QApplication
        from app.ui.properties_dialog import ComponentPropertiesDialog
        from app.canvas.schematic_view import SchematicView
        app=QApplication.instance() or QApplication([])
        part=component("Enkoder Obrotowy",0,0)
        dialog=ComponentPropertiesDialog(part,get_definition(part.library_id),"pl")
        self.assertIsNotNone(dialog.panel_position)
        dialog.panel_position.setCurrentIndex(dialog.panel_position.findData("left"))
        dialog.panel_rotation.setCurrentIndex(dialog.panel_rotation.findData("90"))
        dialog.accept()
        self.assertEqual(dialog.values["simulation_properties"]["sim_panel_position"],"left")
        self.assertEqual(dialog.values["simulation_properties"]["sim_panel_rotation"],"90")
        view=SchematicView(sheet=Sheet())
        first=view.add_component(part.library_id)
        second=view.add_component(part.library_id)
        self.assertNotEqual((first.x,first.y),(second.x,second.y))
        view.close()

    def test_simulation_magnet_motion(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QPointF
        from app.ui.main_window import MainWindow
        from app.core.settings import AppSettings
        app=QApplication.instance() or QApplication([])
        window=MainWindow(AppSettings(setup_complete=True),start_setup=False)
        try:
            coil=component("Cewka Prądotwórcza",200,200,"12","H")
            lamp=component("Żarówka",400,300,"3","W",sim_rated_voltage="12 V")
            magnet=component("Magnes",200,200)
            window.project.sheets=[Sheet(components=[coil,lamp,magnet],wires=[
                wire(coil,0,lamp,0),wire(coil,1,lamp,1)])]
            window._rebuild_tabs()
            window.show_simulation()
            sim=window.simulation_window
            self.assertIsNotNone(sim.circuit,sim.log.toPlainText())
            item=sim.symbols[magnet.id]
            item._capture_magnet(sim)
            item.setPos(QPointF(250,200))
            self.assertGreater(sim.circuit.result.brightness.get(lamp.id,0),0)
        finally:
            if window.simulation_window: window.simulation_window.close()
            window._saved_state=window.project.to_dict()
            window.close()
