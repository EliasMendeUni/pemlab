"""Tests of the instrument helpers with a fake pyvisa resource (no hardware needed)."""

import time

import numpy as np
import pytest

from pemlab_instruments import (
    FunctionGenerator,
    MeasurementLog,
    Oscilloscope,
    PowerSupply,
    edge_duration,
    edge_times,
    find_instruments,
    find_peak,
    measure_current,
    measure_repeated,
    measure_resistance,
    measure_series,
    measure_temperature_pt100,
    measure_timeseries,
    measure_voltage,
    pt100_temperature,
)
from pemlab_instruments.discovery import device_type, variable_names


class FakeResource:
    """Records what is written and answers queries from a dictionary."""

    def __init__(self, answers=None, binary=None):
        self.written = []
        self.queried = []
        self.answers = answers or {}
        self.binary = binary or {}
        self.timeout = None
        self.closed = False

    def write(self, command):
        self.written.append(command)

    def query(self, command):
        self.queried.append(command)
        return self.answers[command]

    def query_binary_values(self, command, datatype="B", container=list):
        return container(self.binary[command])

    def close(self):
        self.closed = True


class FakeManager:
    def __init__(self, devices):
        self.devices = devices  # address -> FakeResource or None (cannot be opened)

    def list_resources(self):
        return tuple(self.devices)

    def open_resource(self, address):
        if self.devices[address] is None:
            raise OSError("cannot open")
        return self.devices[address]


IDN_DMM = "RIGOL TECHNOLOGIES,DM3068,DM3O1,00.01"
IDN_SOURCE = "RIGOL TECHNOLOGIES,DP832,DP8C1,00.01"


def test_device_type_and_names():
    assert device_type(IDN_DMM) == "dmm"
    assert device_type(IDN_SOURCE) == "source"
    assert device_type("RIGOL TECHNOLOGIES,DG1062Z,DG1,00.01") == "awg"
    assert device_type("RIGOL TECHNOLOGIES,DS1054Z,DS1,00.01") == "scope"
    assert device_type("ACME,Gizmo,1,2") == "device"
    assert device_type(None) == "device"
    assert variable_names([IDN_DMM, IDN_SOURCE, IDN_DMM]) == ["dmm_1", "source_1", "dmm_2"]


def test_find_instruments_prints_code(capsys):
    manager = FakeManager({
        "TCPIP::141.48.16.191::INSTR": FakeResource({"*IDN?": IDN_DMM + "\n"}),
        "TCPIP::141.48.16.192::INSTR": FakeResource({"*IDN?": IDN_SOURCE}),
        "ASRL1::INSTR": None,
    })
    find_instruments(manager)
    out = capsys.readouterr().out
    assert "dmm_1_add = 'TCPIP::141.48.16.191::INSTR'" in out
    assert "dmm_1 = rm.open_resource(dmm_1_add)" in out
    assert "source_1 = PowerSupply(rm.open_resource(source_1_add))" in out
    assert "from pemlab_instruments import PowerSupply" in out
    assert "no answer" in out  # the port that could not be opened
    assert manager.devices["TCPIP::141.48.16.191::INSTR"].closed


def test_find_instruments_without_devices(capsys):
    find_instruments(FakeManager({}))
    assert "No instruments found" in capsys.readouterr().out


def test_measure_voltage_sends_the_commands_and_returns_a_float():
    dmm = FakeResource({":MEASure:VOLTage:DC?": "1.2345\n"})
    assert measure_voltage(dmm, range=1) == 1.2345
    assert dmm.written == [":MEASure MANU", ":MEASure:VOLTage:DC 1"]


def test_measure_current_resistance_and_ac():
    dmm = FakeResource({
        ":MEASure:CURRent:DC?": "0.001",
        ":MEASure:VOLTage:AC?": "2.0",
        ":MEASure:RESistance?": "100.5",
        ":MEASure:FRESistance?": "99.9",
    })
    assert measure_current(dmm) == 0.001
    assert measure_voltage(dmm, ac=True) == 2.0
    assert measure_resistance(dmm) == 100.5
    assert measure_resistance(dmm, four_wire=True) == 99.9
    assert ":MEASure:CURRent:DC" in dmm.written  # no range: command without argument


def test_pt100_temperature():
    assert pt100_temperature(100.0) == pytest.approx(0.0, abs=1e-9)
    assert pt100_temperature(138.5055) == pytest.approx(100.0, abs=0.01)
    assert pt100_temperature(80.306) == pytest.approx(-50.0, abs=0.01)
    assert pt100_temperature(1385.055, r0=1000) == pytest.approx(100.0, abs=0.01)
    dmm = FakeResource({":MEASure:FRESistance?": "109.73"})
    assert measure_temperature_pt100(dmm) == pytest.approx(25.0, abs=0.05)


def test_power_supply():
    resource = FakeResource()
    source = PowerSupply(resource)
    source.settings(1.1, 0.1)
    source.on()
    source.off()
    source.settings(5, 0.5, channel=2)
    assert resource.written == [
        "APPL CH1,1.1,0.1", "OUTPUT CH1,ON", "OUTPUT CH1,OFF", "APPL CH2,5,0.5",
    ]


def test_power_supply_output_switches_off_after_an_error():
    resource = FakeResource()
    source = PowerSupply(resource)
    with pytest.raises(RuntimeError), source.output():
        raise RuntimeError("boom")
    assert resource.written == ["OUTPUT CH1,ON", "OUTPUT CH1,OFF"]


def test_function_generator():
    resource = FakeResource()
    awg = FunctionGenerator(resource)
    awg.settings("square", frequency=500, amplitude=2, offset=0.5)
    awg.on()
    awg.off(channel=2)
    assert resource.written == [
        ":SOURce1:APPLy:SQUare 500,2,0.5,0", ":OUTPut1 ON", ":OUTPut2 OFF",
    ]
    with pytest.raises(ValueError):
        awg.settings("triangle-ish")


def test_oscilloscope_measure_waveform_and_screenshot(tmp_path):
    preamble = "0,0,3,1,0.5,-1.0,2,0.25,10,128"  # x: 0.5 s steps; y: 0.25 V per step
    resource = FakeResource(
        {":MEASure:ITEM? VPP,CHANnel2": "3.3", ":WAVeform:PREamble?": preamble},
        {":WAVeform:DATA?": [128, 132, 136], ":DISPlay:DATA? ON,OFF,PNG": [137, 80, 78, 71]},
    )
    scope = Oscilloscope(resource)
    assert scope.measure("vpp", channel=2) == 3.3
    time, voltage = scope.read_waveform(channel=1)
    expected_voltage = [(128 - 10 - 128) * 0.25, (132 - 138) * 0.25, (136 - 138) * 0.25]
    expected_time = [(0 - 2) * 0.5 - 1.0, (1 - 2) * 0.5 - 1.0, 0 * 0.5 - 1.0]
    assert voltage.tolist() == pytest.approx(expected_voltage)
    assert time.tolist() == pytest.approx(expected_time)
    path = scope.screenshot(tmp_path / "shots" / "scope.png")
    assert path.name.startswith("scope_") and path.suffix == ".png"
    assert path.read_bytes() == bytes([137, 80, 78, 71])
    with pytest.raises(ValueError):
        scope.measure("nonsense")


def test_measurement_log_saves_csv_in_pemlab_columns(tmp_path):
    log = MeasurementLog("U [V]", "I [A]")
    log.add(1, 0.001)
    log.add(2, 0.002)
    with pytest.raises(ValueError):
        log.add(3)
    path = log.save(tmp_path / "data" / "r.csv")
    assert path.name.startswith("r_") and path.suffix == ".csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines == ["U [V],I [A]", "1,0.001", "2,0.002"]
    assert len(log) == 2


def test_measurement_log_from_arrays():
    log = MeasurementLog.from_arrays(["t [s]", "U [V]"], np.array([0, 1]), np.array([5, 6]))
    assert log.rows == [(0.0, 5.0), (1.0, 6.0)]


def test_measure_series_and_repeated():
    state = {"u": 0.0}
    log = measure_series(
        [1, 2, 3],
        lambda value: state.update(u=value),
        lambda: (state["u"] / 10, state["u"] / 5),
        ["U [V]", "I [A]", "P [W]"],
        settle=0,
        verbose=False,
    )
    assert log.rows == [(1.0, 0.1, 0.2), (2.0, 0.2, 0.4), (3.0, 0.3, 0.6)]
    counter = iter(range(5))
    assert measure_repeated(lambda: next(counter), n=3) == [0, 1, 2]


def test_measure_timeseries_uses_the_real_time():
    log = measure_timeseries(lambda: 1.0, duration=0.03, interval=0.01, columns=["t [s]", "U [V]"])
    times = [row[0] for row in log.rows]
    assert len(times) == 4
    assert times == sorted(times)
    assert all(t >= k * 0.01 - 1e-3 for k, t in enumerate(times))

    def slow():
        time.sleep(0.03)  # slower than the interval: the time axis shows what really happened
        return 1.0

    slow_log = measure_timeseries(slow, duration=0.02, interval=0.01, columns=["t [s]", "U [V]"])
    assert slow_log.rows[-1][0] >= 0.05


def test_oscilloscope_stop_run_and_stopped():
    resource = FakeResource()
    scope = Oscilloscope(resource)
    scope.stop()
    scope.run()
    scope.single()
    with scope.stopped():
        pass
    assert resource.written == [":STOP", ":RUN", ":SINGle", ":STOP", ":RUN"]


def test_function_generator_output_switches_off_after_an_error():
    resource = FakeResource()
    awg = FunctionGenerator(resource)
    with pytest.raises(RuntimeError), awg.output(channel=2):
        raise RuntimeError("boom")
    assert resource.written == [":OUTPut2 ON", ":OUTPut2 OFF"]


def test_edge_times_and_duration():
    t = np.linspace(0, 10, 1001)
    u = np.where(t < 2, 0.0, 1.0) + np.where(t > 6, 0.4, 0.0) - np.where(t > 8, 1.4, 0.0)
    assert edge_times(t, u, level=0.5, rising=True) == pytest.approx([2.0], abs=0.02)
    assert edge_times(t, u, level=0.5, rising=False) == pytest.approx([8.0], abs=0.02)
    # a pulse and a smaller echo: a level below the echo finds both
    echo = np.where((t > 2) & (t < 3), 1.0, 0.0) + np.where((t > 6) & (t < 7), 0.3, 0.0)
    assert edge_times(t, echo, level=0.15) == pytest.approx([2.0, 6.0], abs=0.02)


def test_edge_duration_of_a_linear_ramp():
    t = np.linspace(0, 10, 1001)
    u = np.clip((t - 2) / 4, 0, 1)  # rises from t=2 to t=6, fall time: reverse
    assert edge_duration(t, u) == pytest.approx(0.8 * 4, abs=0.02)
    assert edge_duration(t, u[::-1].copy(), rising=False) == pytest.approx(0.8 * 4, abs=0.02)
    with pytest.raises(ValueError):
        edge_duration(t, np.zeros_like(t) + np.where(t > 5, 1e-9, 0.0), rising=False)


def test_find_peak_refines_between_the_samples():
    x = np.arange(0, 6.0)
    y = -((x - 2.3) ** 2) + 5
    assert find_peak(x, y) == pytest.approx((2.3, 5.0), abs=1e-9)
    assert find_peak(x, x) == pytest.approx((5.0, 5.0))  # maximum at the edge: the sample


def test_afg1022_commands():
    from pemlab_instruments import AFG1022

    resource = FakeResource()
    awg = AFG1022(resource)
    awg.settings("sine", frequency=500, amplitude=1)
    awg.set_frequency(700)
    with awg.output():
        pass
    assert "SOURce1:FUNCtion:SHAPe SINusoid" in resource.written
    assert "SOURce1:VOLTage:LEVel:IMMediate:AMPLitude 1Vpp" in resource.written
    assert resource.written[-3:] == [
        "SOURce1:FREQuency:FIXed 700Hz",
        "OUTPut1:STATe ON",
        "OUTPut1:STATe OFF",
    ]


def test_sweep_saves_row_by_row_and_survives_ctrl_c(tmp_path):
    from pemlab_instruments import LogSweep

    path = tmp_path / "sub" / "h.csv"
    with LogSweep(1, 100, 3, columns=["f [Hz]", "U [V]"], save=path) as sweep:
        for f in sweep:
            sweep.add(2 * f)
            if f > 5:
                raise KeyboardInterrupt
    assert sweep.interrupted
    assert len(sweep.log) == 2
    assert sweep.save_path.name.startswith("h_")  # date and time are part of the file name
    assert not path.exists()
    lines = sweep.save_path.read_text(encoding="utf-8").splitlines()
    assert lines == ["f [Hz],U [V]", "1,2", "10,20"]


def test_timestamped_path_has_date_and_time_and_never_reuses_a_file(tmp_path):
    from datetime import datetime

    from pemlab_instruments import timestamped_path

    when = datetime(2026, 11, 10, 14, 30, 5)
    first = timestamped_path(tmp_path / "hp.csv", when)
    assert first == tmp_path / "hp_2026-11-10_14-30-05.csv"
    first.write_text("x", encoding="utf-8")
    second = timestamped_path(tmp_path / "hp.csv", when)  # same second: a counter, no overwrite
    assert second == tmp_path / "hp_2026-11-10_14-30-05_2.csv"
    second.write_text("x", encoding="utf-8")
    assert timestamped_path(tmp_path / "hp.csv", when).name == "hp_2026-11-10_14-30-05_3.csv"


def test_repeated_measurements_do_not_overwrite_each_other(tmp_path):
    from pemlab_instruments import LinSweep

    log = MeasurementLog("U [V]")
    log.add(1)
    paths = {log.save(tmp_path / "m.csv"), log.save(tmp_path / "m.csv")}
    assert len(paths) == 2 and all(p.exists() for p in paths)
    assert log.save(tmp_path / "plain.csv", timestamp=False) == tmp_path / "plain.csv"

    saved = []
    for _ in range(2):
        with LinSweep(1, 2, 2, columns=["x", "y"], save=tmp_path / "s.csv") as sweep:
            for x in sweep:
                sweep.add(x)
        saved.append(sweep.save_path)
    assert saved[0] != saved[1] and all(p.exists() for p in saved)
    with LinSweep(1, 2, 2, columns=["x", "y"], save=tmp_path / "t.csv", timestamp=False) as fixed:
        pass
    assert fixed.save_path == tmp_path / "t.csv"


def test_timed_uses_real_time_and_stops_after_duration():
    from pemlab_instruments import Timed

    with Timed(0.02, columns=["t [s]", "x"], duration=0.06) as run:
        for _ in run:
            run.add(1.0)
    assert len(run.log) == 4
    assert run.log.rows[-1][0] >= 0.06


def test_live_plot_follows_the_rows():
    import matplotlib

    matplotlib.use("Agg")
    from pemlab_instruments import LinSweep, LivePlot

    with LinSweep(1, 3, 3, columns=["f [Hz]", "U_e [V]", "U_a [V]"]) as sweep:
        plot = LivePlot(sweep, x="f [Hz]", y=lambda r: r["U_a [V]"] / r["U_e [V]"])
        for f in sweep:
            sweep.add(2.0, f)
    assert list(plot.line.get_xdata()) == [1, 2, 3]
    assert list(plot.line.get_ydata()) == [0.5, 1.0, 1.5]


def test_live_plot_save_has_date_and_time(tmp_path):
    from pemlab_instruments import LinSweep, LivePlot

    with LinSweep(1, 2, 2, columns=["x", "y"]) as sweep:
        plot = LivePlot(sweep, x="x", y="y")
        for x in sweep:
            sweep.add(x)
    first = plot.save(tmp_path / "plots" / "p.png")
    second = plot.save(tmp_path / "plots" / "p.png")
    assert first != second and first.name.startswith("p_") and first.exists() and second.exists()
    assert plot.save(tmp_path / "plain.png", timestamp=False) == tmp_path / "plain.png"


def test_wait_for_input_uses_the_console_without_live_plot(monkeypatch):
    from pemlab_instruments import Sweep

    prompts = []
    monkeypatch.setattr("builtins.input", prompts.append)
    with Sweep([1], columns=["x"]) as sweep:
        sweep.wait_for_input("set it")
    assert prompts == ["set it "]


@pytest.mark.parametrize("key, rows", [("enter", 2), ("ctrl+c", 0)])
def test_wait_for_input_takes_keys_from_the_plot_window(monkeypatch, key, rows):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backend_bases import KeyEvent

    from pemlab_instruments import LivePlot, Sweep

    with Sweep([1, 2], columns=["x", "y"]) as sweep:
        plot = LivePlot(sweep, x="x", y="y")

        def press(_):
            canvas = plot.fig.canvas
            canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", canvas, key))

        monkeypatch.setattr(plt, "pause", press)
        for x in sweep:
            sweep.wait_for_input()
            sweep.add(x)
    assert len(sweep.log) == rows
    assert sweep.interrupted == (key == "ctrl+c")
    plt.close(plot.fig)
