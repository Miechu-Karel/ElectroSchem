"""Educational behaviour definitions for the 1.5.0alfa8 catalogue."""
from app.libraries.simulation_catalog import P, Behavior, approximate


def behavior(definition):
    name = definition.name
    if name.startswith("DIP-Switch "):
        bits = int(name.split()[1].split("-")[0])
        return approximate("dip_switch", [
            P("sim_mask", "ON switches (bit mask)", "Włączone przełączniki (maska bitowa)", default="0", minimum=0, maximum=(1 << bits) - 1),
        ], en="Independent SPST contacts. Click an individual switch to toggle it; bit 0 controls switch 1.",
            pl="Niezależne styki SPST. Kliknij konkretny przełącznik, aby zmienić jego stan; bit 0 steruje przełącznikiem 1.")
    if name in {"Grove MMA7660FC", "Grove LSM6DS3 105020012", "Akcelerometr MPU6050"}:
        parameters=[
            P("sim_nominal_voltage", "Model supply voltage", "Napięcie zasilania modelu", "V", "3.3 V"),
            P("sim_load_current", "Model supply current", "Prąd zasilania modelu", "A", "1 mA"),
            P("sim_address", "I2C address (hexadecimal)", "Adres I2C (szesnastkowo)", default="0x4C" if "MMA7660" in name else "0x68" if "MPU6050" in name else "0x6A"),
            P("sim_x", "X acceleration", "Przyspieszenie X", default="0", minimum=-2, maximum=2),
            P("sim_y", "Y acceleration", "Przyspieszenie Y", default="0", minimum=-2, maximum=2),
            P("sim_z", "Z acceleration", "Przyspieszenie Z", default="1", minimum=-2, maximum=2),
        ]
        if "LSM6DS3" in name or "MPU6050" in name:
            parameters.extend(P(f"sim_g{axis}", f"{axis.upper()} angular velocity (°/s)", f"Prędkość kątowa {axis.upper()} (°/s)", default="0", minimum=-2000, maximum=2000) for axis in "xyz")
        return approximate("i2c_motion_sensor", parameters, en="Educational I2C motion sensor model. Register access is routed through the simulated I2C bus.",
            pl="Edukacyjny model czujnika ruchu I2C. Dostęp do rejestrów odbywa się przez emulowaną magistralę I2C.")
    if name == "Czujnik magnetyczny":
        return approximate("digital_sensor", [P("sim_active", "Magnet present", "Magnes wykryty", default="false",
            choices=(("false", "No", "Nie"), ("true", "Yes", "Tak")))],
            en="Digital output; move the interactive magnet near the sensor.",
            pl="Wyjście cyfrowe; przesuń interaktywny magnes w pobliże czujnika.")
    if name == "Transformator edukacyjny":
        return approximate("transformer", [P("sim_ratio", "Secondary / primary voltage ratio", "Przekładnia wtórne / pierwotne", default="1", minimum=.001, maximum=100)],
            en="Simplified ideal AC transformer. The entered ratio scales secondary voltage; current scales inversely.",
            pl="Uproszczony transformator idealny AC. Podana przekładnia skaluje napięcie wtórne, a prąd zmienia się odwrotnie.")
    if name == "Fotodioda":
        return approximate("diode", [P("sim_forward_voltage","Forward voltage","Napięcie przewodzenia","V","0.7 V"),
                                    P("sim_max_current","Maximum current","Maksymalny prąd","A","20 mA")],
                           en="Educational photodiode represented by its diode junction.",
                           pl="Edukacyjna fotodioda odwzorowana jako złącze diodowe.")
    if name == "Fototranzystor NPN":
        return approximate("phototransistor", [P("sim_light","Relative illumination","Względne oświetlenie",default="1",minimum=0,maximum=1),
                                    P("sim_max_current","Collector current limit","Limit prądu kolektora","A","100 mA")],
                           en="Educational NPN phototransistor model.",
                           pl="Edukacyjny model fototranzystora NPN.")
    if name == "Mostek prostowniczy":
        return approximate("bridge_rectifier", [], en="Four-diode full-wave rectifier.",
                           pl="Czterodiodowy mostek prostowniczy pełnookresowy.")
    if name in {"Cewka na Magnes", "Cewka Prądotwórcza"}:
        return approximate("inductor", [P("sim_induced_voltage", "Induced voltage", "Napięcie indukowane", "V", "0 V", minimum=-12, maximum=12)], "H",
            en="Move the interactive magnet through the coil to induce an educational AC voltage.",
            pl="Przesuwaj interaktywny magnes przez cewkę, aby indukować edukacyjne napięcie zmienne.")
    if name == "Magnes":
        return Behavior("connector", note_en="Movable visual stimulus for magnetic sensors and the generator coil.",
                        note_pl="Ruchomy bodziec dla czujników magnetycznych i cewki generatora.")
    if name in {"Antena nadawcza RF", "Antena odbiorcza RF"}:
        return Behavior("connector", note_en="Near-field educational link; carrier, modulation and RF protocol are not modelled.",
                        note_pl="Edukacyjne łącze bliskiego zasięgu; nośna, modulacja i protokół RF nie są modelowane.")
    if name == "Transoptor szczelinowy":
        return approximate("opto", [P("sim_forward_voltage", "Input forward voltage", "Napięcie przewodzenia wejścia", "V", "1.2 V"),
                                    P("sim_ctr", "Current transfer ratio (1 = 100%)", "Współczynnik CTR (1 = 100%)", default="0.5"),
                                    P("sim_beam_blocked", "Beam blocked", "Wiązka przerwana", default="false",
                                      choices=(("false","Clear","Przepuszczona"),("true","Blocked","Przerwana")))],
                           en="Hover over the optical arrows to interrupt the beam.",
                           pl="Najedź kursorem na strzałki optyczne, aby przerwać wiązkę.")
    return None
