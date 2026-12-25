"""Parts for the 1.5.0alfa9d educational simulator."""


def install(add, terminals):
    parts = []

    def part(category, name, en, pins, **kwargs):
        add(name, en, pins, **kwargs)
        parts.append((category, name))

    part("Czujniki", "Grove MMA7660FC", "Grove 3-Axis Accelerometer MMA7660FC",
         "SCL|SDA|VCC|GND", prefix="s_MMA7660FC__", symbol="module",
         variant="Grove I2C module; educational motion and register model")
    for bits in (3, 4, 6, 8, 10):
        width=80
        y_positions=tuple((i-bits//2)*20 for i in range(bits))
        pins=terminals(*[(f"IN{i+1}",f"IN{i+1}",-40,y) for i,y in enumerate(y_positions)],
                       *[(f"OUT{i+1}",f"OUT{i+1}",40,y) for i,y in enumerate(y_positions)])
        part("Czujniki", f"DIP-Switch {bits}-bit", f"{bits}-bit DIP Switch",
             pins, symbol="dip_switch", width=width, height=bits*20+40,
             library_id=f"moduły-i-interfejsy-dip-switch-{bits}-bit",
             variant=f"{bits} independent SPST switches; each IN-OUT pair closes when its bit is ON")
    part("Czujniki", "Transoptor szczelinowy", "Slotted Optointerrupter",
         terminals((1,"A",-40,-20),(2,"K",-40,20),(3,"C",40,-20),(4,"E",40,20)),
         symbol="opto", width=80,height=80, variant="Generic IR LED and phototransistor in a slotted U-shaped package")
    part("Elementy pasywne", "Transformator edukacyjny", "Educational Transformer",
         terminals((1,"PRI1",-80,-40),(2,"PRI2",-80,40),(3,"SEC1",80,-40),(4,"SEC2",80,40)),
         symbol="transformer", width=160,height=120,
         variant="Two isolated windings with an ideal educational coupling model")
    part("Elementy pasywne", "Cewka na Magnes", "Generator Coil",
         terminals((1,"1",-100,0),(2,"2",100,0)), symbol="magnet_coil", unit="H", width=200,height=120,
         variant="Interactive magnet motion induces an educational voltage across the coil")
    part("Moduły i interfejsy", "Antena nadawcza RF", "RF Transmit Antenna",
         terminals((1,"RF",-40,60),(2,"GND",40,60)), symbol="rf_antenna_tx", width=120,height=140,
         variant="Educational near-field link; no carrier or RF protocol")
    part("Moduły i interfejsy", "Antena odbiorcza RF", "RF Receive Antenna",
         terminals((1,"RF",-20,20),(2,"GND",20,20)), symbol="rf_antenna_rx", width=120,height=140,
         variant="Educational near-field link; no carrier or RF protocol")
    part("Czujniki", "Czujnik magnetyczny", "Magnetic Sensor", "VCC|GND|OUT",
         symbol="module", variant="Digital magnetic-field sensor; interactive magnet stimulus")
    part("Półprzewodniki", "Fotodioda", "Photodiode",
         terminals(("A","A",-40,0),("K","K",40,0)), symbol="diode", width=80,height=40,
         variant="Educational photodiode; diode junction model")
    part("Półprzewodniki", "Fototranzystor NPN", "Phototransistor NPN",
         terminals(("C","C",40,-20),("E","E",40,20)), symbol="phototransistor", width=80,height=80,
         variant="Educational NPN phototransistor; transistor model")
    part("Półprzewodniki", "Mostek prostowniczy", "Bridge Rectifier",
         terminals(("~1","~1",-60,-20),("~2","~2",-60,20),("+","+",60,-20),("−","−",60,20)),
         symbol="bridge_rectifier", width=120,height=80,
         variant="Four-diode full-wave rectifier")
    part("Elementy interaktywne", "Magnes", "Magnet", [],
         symbol="magnet", width=80, height=80,
         library_id="elementy-interaktywne-magnes-interaktywny",
         variant="Movable magnetic stimulus for the magnetic sensor and coil generator")
    return parts
