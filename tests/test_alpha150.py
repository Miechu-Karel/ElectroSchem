"""Regression checks for the 1.5.0alfa8 simulation APIs and catalogue."""
import unittest

from app.libraries.built_in import get_definition
from app.libraries.menu_groups import subgroup
from app.libraries.simulation_catalog import behavior_for
from app.core.models import Sheet
from app.simulation.engine import Circuit
from app.simulation.python_board import PythonBoard
from app.ui.main_window import APP_VERSION
from test_simulation import component
from test_simulation_alpha2 import Bench


class Alpha150Tests(unittest.TestCase):
    def test_pnp_emitter_is_upper_and_collector_lower(self):
        from app.libraries.built_in import BUILT_IN_ITEMS
        definition = next(d for d in BUILT_IN_ITEMS if d.symbol == "pnp")
        pins = {p.name: p for p in definition.pins}
        self.assertLess(pins["E"].y, pins["C"].y)

    def test_external_labels_end_on_grid_and_modules_have_compact_bounds(self):
        from PySide6.QtWidgets import QApplication
        from app.libraries.built_in import BUILT_IN_ITEMS
        from app.core.models import ComponentInstance
        from app.canvas.component_item import ComponentItem
        app = QApplication.instance() or QApplication([])
        for definition in BUILT_IN_ITEMS:
            with self.subTest(component=definition.name):
                item = ComponentItem(ComponentInstance(definition.id, 0, 0, value="12", unit="V"))
                for index, rect in enumerate(item.label_rects()):
                    if not rect.isEmpty():
                        edge = rect.top() if index == 1 else rect.bottom()
                        self.assertEqual(edge % 20, 0)
                        path = item._label_path("12 V", rect, align_top=index == 1)
                        actual = path.boundingRect().top() if index == 1 else path.boundingRect().bottom()
                        self.assertAlmostEqual(actual, edge)
                hit = item.shape().boundingRect()
                from app.canvas.catalog_geometry import MODEL_INK
                left, top, right, bottom = MODEL_INK[definition.id]
                model = item._grid_bounds(left, top, right, bottom)
                self.assertLessEqual(hit.left(), model.left())
                self.assertGreaterEqual(hit.right(), model.right())

    def test_entire_catalog_ink_and_captions_fit_grid_hitboxes(self):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QPicture, QPainter
        from app.libraries.built_in import BUILT_IN_ITEMS
        from app.core.models import ComponentInstance
        from app.canvas.component_item import ComponentItem
        app = QApplication.instance() or QApplication([])
        for definition in BUILT_IN_ITEMS:
            for standard in ("EN", "IEEE/ANSI"):
                with self.subTest(component=definition.name, standard=standard):
                    instance = ComponentInstance(definition.id, 0, 0, value="12", unit="V")
                    item = ComponentItem(instance, standard=standard)
                    hit = item.shape().boundingRect()
                    for edge in (hit.left(), hit.top(), hit.right(), hit.bottom()):
                        self.assertEqual(edge % 20, 0)
                    for pin in definition.pins:
                        self.assertEqual(pin.x % 20, 0)
                        self.assertEqual(pin.y % 20, 0)
                    for caption in item.label_rects():
                        if not caption.isEmpty():
                            self.assertTrue(hit.contains(caption))
                    picture = QPicture()
                    painter = QPainter(picture)
                    item.paint(painter, None)
                    painter.end()
                    # Qt's recording bounds include the pen cap and pin circles.
                    self.assertTrue(hit.adjusted(-4, -4, 4, 4).contains(picture.boundingRect()))

    def test_catalog_hitboxes_follow_grid_and_contain_captions(self):
        from PySide6.QtWidgets import QApplication
        from app.libraries.built_in import AVAILABLE_ITEMS
        from app.core.models import ComponentInstance
        from app.canvas.component_item import ComponentItem
        app=QApplication.instance() or QApplication([])
        for definition in AVAILABLE_ITEMS:
            with self.subTest(component=definition.name):
                item=ComponentItem(ComponentInstance(definition.id,0,0))
                hit=item.shape().boundingRect()
                for edge in (hit.left(),hit.top(),hit.right(),hit.bottom()):
                    self.assertAlmostEqual(edge/20,round(edge/20))
                for caption in item.label_rects():
                    if not caption.isEmpty(): self.assertTrue(hit.contains(caption))

    def test_version_and_sensor_subcategories(self):
        self.assertEqual(APP_VERSION, "1.5.0")
        for name in ("Grove MMA7660FC", "Grove LSM6DS3 105020012", "Akcelerometr MPU6050"):
            self.assertEqual(subgroup(get_definition(component(name, 0, 0).library_id))[1], "Akcelerometry i Żyroskopy")
        for bits in (3, 4, 6, 8, 10):
            definition=get_definition(component(f"DIP-Switch {bits}-bit",0,0).library_id)
            self.assertEqual(definition.category,"Czujniki")
            self.assertEqual([pin.name for pin in definition.pins[:bits]],[f"IN{i}" for i in range(1,bits+1)])
            self.assertEqual([pin.name for pin in definition.pins[bits:]],[f"OUT{i}" for i in range(1,bits+1)])
            self.assertTrue(all(definition.pins[i+1].y-definition.pins[i].y==20 for i in range(bits-1)))
            self.assertEqual(subgroup(definition)[1],"Przełączniki DIP")
            self.assertNotIn("sim_bits",{p.key for p in behavior_for(definition).parameters})

    def test_dip_inputs_toggle_independently_in_circuit(self):
        bench=Bench(); supply,ground=bench.power()
        dip=bench.add("DIP-Switch 3-bit")
        resistor=bench.add("Rezystor","1","kΩ")
        bench.connect(supply,0,dip,"IN1"); bench.connect(dip,"OUT1",resistor,0); bench.connect(resistor,1,ground,0)
        circuit=bench.circuit(); circuit.step()
        device=next(device for device in circuit.devices if device.component.id==dip.id)
        device.parameters["sim_mask"]=1
        result=circuit.step()
        self.assertAlmostEqual(result.currents[resistor.id],.005,places=5)
        self.assertEqual(device.parameters["sim_mask"],1)

    def test_python_i2c_api_routes_register_reads(self):
        board=get_definition(component("Raspberry Pi 5",0,0).library_id)
        script=PythonBoard("import smbus2\nbus=smbus2.SMBus(1)\nprint(bus.read_i2c_block_data(0x6A, 0x28, 3))\n",board)
        calls=[]
        script.bus_read=lambda bus,address,register:(calls.append((bus,address,register)) or register)
        script.advance(.01)
        self.assertEqual(calls,[(1,0x6A,0x28),(1,0x6A,0x29),(1,0x6A,0x2A)])
        self.assertIn("40, 41, 42",script.serial)

    def test_python_spidev_configures_and_routes_transfer(self):
        board=get_definition(component("Raspberry Pi 5",0,0).library_id)
        script=PythonBoard("import spidev\nspi=spidev.SpiDev()\nspi.open(0, 1)\nspi.mode=3\nprint(spi.xfer2([1, 2, 3]))\n",board)
        calls=[]
        script.spi_transfer=lambda bus,device,data,mode:(calls.append((bus,device,data,mode)) or [3,2,1])
        script.advance(.01)
        self.assertEqual(calls,[(0,1,[1,2,3],3)])
        self.assertIn("3, 2, 1",script.serial)

    def test_python_uart_serial_routes_bytes(self):
        board=get_definition(component("Raspberry Pi 5",0,0).library_id)
        sender=PythonBoard("import serial\nport=serial.Serial('/dev/ttyS0', 9600)\nport.write(b'hello')\n",board)
        receiver=PythonBoard("import serial\nport=serial.Serial('/dev/ttyS0', 9600)\n",board)
        receiver.advance(.01)
        sender.uart_write=receiver.receive_uart
        sender.advance(.01)
        self.assertEqual(receiver.uart_objects[0]["rx"],b"hello")

    def test_unsupported_hardware_import_explains_supported_apis(self):
        board=get_definition(component("Raspberry Pi 5",0,0).library_id)
        script=PythonBoard("import hardware\n",board)
        with self.assertRaisesRegex(ValueError,"third-party module is not available"):
            script.advance(.01)

    def test_new_part_pins_and_models_are_simulatable(self):
        encoder=get_definition(component("Enkoder Obrotowy",0,0).library_id)
        self.assertEqual([pin.name for pin in encoder.pins], ["A","COM","B","SW-SIG","SW-GND"])
        opto=get_definition(component("Transoptor szczelinowy",0,0).library_id)
        self.assertEqual([(pin.name,pin.x) for pin in opto.pins],[("A",-40),("K",-40),("C",40),("E",40)])
        for name,kind in (("Transformator edukacyjny","transformer"),("Cewka Prądotwórcza","inductor"),("Antena nadawcza RF","connector"),("Antena odbiorcza RF","connector")):
            self.assertEqual(behavior_for(get_definition(component(name,0,0).library_id)).kind,kind)
        transformer=behavior_for(get_definition(component("Transformator edukacyjny",0,0).library_id))
        self.assertIn("sim_ratio",{parameter.key for parameter in transformer.parameters})
        magnet=get_definition(component("Magnes",0,0).library_id)
        self.assertEqual(magnet.name,"Magnes")
        self.assertEqual(magnet.id,"elementy-interaktywne-magnes-interaktywny")
        for name,kind in (("Fotodioda","diode"),("Fototranzystor NPN","phototransistor"),("Mostek prostowniczy","bridge_rectifier")):
            self.assertEqual(behavior_for(get_definition(component(name,0,0).library_id)).kind,kind)

    def test_transformer_scales_voltage_and_current_with_ratio(self):
        bench=Bench(); supply,ground=bench.power()
        transformer=bench.add("Transformator edukacyjny",sim_ratio="2")
        load=bench.add("Rezystor","1","kΩ")
        bench.connect(supply,0,transformer,"PRI1")
        bench.connect(transformer,"PRI2",ground,0)
        bench.connect(transformer,"SEC1",load,0)
        bench.connect(load,1,transformer,"SEC2")
        circuit=bench.circuit(); result=circuit.step()
        secondary=circuit.netlist.pins[transformer.id,2]
        secondary_return=circuit.netlist.pins[transformer.id,3]
        self.assertAlmostEqual(result.voltages[secondary]-result.voltages[secondary_return],10,places=3)
        self.assertAlmostEqual(result.currents[load.id],.01,places=5)

    def test_bridge_rectifier_runs_as_four_diode_network(self):
        bench=Bench(); supply,ground=bench.power()
        bridge=bench.add("Mostek prostowniczy")
        load=bench.add("Rezystor","1","kΩ")
        bench.connect(supply,0,bridge,"~1")
        bench.connect(ground,0,bridge,"~2")
        bench.connect(bridge,"+",load,0)
        bench.connect(load,1,bridge,"−")
        circuit=bench.circuit(); result=circuit.step()
        self.assertGreater(result.currents[load.id],0)

    def test_slotted_opto_does_not_block_simulation_with_open_output(self):
        bench=Bench(); supply,ground=bench.power()
        opto=bench.add("Transoptor szczelinowy")
        resistor=bench.add("Rezystor","1","kΩ")
        bench.connect(supply,0,resistor,0)
        bench.connect(resistor,1,opto,"A")
        bench.connect(opto,"K",ground,0)
        circuit=bench.circuit()
        circuit.step()
        device=next(d for d in circuit.devices if d.component.id==opto.id)
        self.assertIn("sim_beam_blocked",device.parameters)

    def test_interactive_magnet_is_a_valid_loose_simulation_part(self):
        magnet=component("Magnes",0,0)
        circuit=Circuit(Sheet(components=[magnet]))
        self.assertIsNotNone(circuit.step())

    def test_magnet_coil_has_h_unit_and_can_start_simulation(self):
        bench=Bench(); supply,ground=bench.power()
        coil=bench.add("Cewka Prądotwórcza","1","H")
        resistor=bench.add("Rezystor","1","kΩ")
        bench.connect(supply,0,coil,0)
        bench.connect(coil,1,resistor,0)
        bench.connect(resistor,1,ground,0)
        circuit=bench.circuit()
        self.assertEqual(next(d for d in circuit.devices if d.component.id==coil.id).kind,"inductor")
        circuit.step()



if __name__=="__main__":
    unittest.main()
