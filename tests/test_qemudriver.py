import subprocess

import pytest

from labgrid.driver import QEMUDriver
from labgrid.driver.exception import ExecutionError
from labgrid import Environment

@pytest.fixture
def qemu_env(tmpdir):
    p = tmpdir.join("config.yaml")
    p.write(
        """
        targets:
          main:
            role: foo
        images:
          kernel: "test.zImage"
          disk: "test.qcow2"
          dtb: "test.dtb"
        tools:
          qemu: "qemu-system-arm"
        paths:
          rootfs: "test/path"
        """
    )
    return Environment(str(p))

@pytest.fixture
def qemu_target(qemu_env):
    return qemu_env.get_target()

@pytest.fixture
def qemu_driver(qemu_target, qemu_mock):
    q = QEMUDriver(
        qemu_target,
        "qemu",
        qemu_bin="qemu",
        machine='',
        cpu='',
        memory='',
        boot_args='',
        extra_args='',
        kernel='kernel',
        rootfs='rootfs')
    return q

@pytest.fixture
def qemu_mock(mocker):
    popen_mock = mocker.patch('subprocess.Popen')
    instance_mock = mocker.MagicMock()

    instance_mock.wait = mocker.MagicMock(side_effect=subprocess.TimeoutExpired(cmd='qemu', timeout=0.5))
    instance_mock.communicate = mocker.MagicMock(return_value=(b"", b""))
    popen_mock.return_value = instance_mock

    select_mock = mocker.patch('select.select')
    select_mock.return_value = True, None, None

    socket_mock = mocker.patch('socket.socket')
    socket_mock.return_value.accept.return_value = mocker.MagicMock(), ''

    qmp_file_mock = socket_mock.return_value.accept.return_value[0].makefile.return_value
    qmp_file_mock.readline.return_value = b"""
    {
      "QMP": {
        "version": {}
      },
      "return": {}
    }
    """

    version_mock = mocker.patch('subprocess.run')
    version_mock.return_value.returncode = 0
    version_mock.return_value.stdout = "QEMU emulator version 4.2.1"

    return popen_mock

@pytest.fixture
def qemu_qmp_mock(mocker):
    monitor_mock = mocker.patch('labgrid.driver.qemudriver.QMPMonitor')
    monitor_mock.return_value.execute.return_value = {'return': {}}
    return monitor_mock

def test_qemu_instance(qemu_driver):
    assert (isinstance(qemu_driver, QEMUDriver))

def test_qemu_base_args_optional(qemu_target, qemu_mock):
    q = QEMUDriver(
        qemu_target,
        "qemu_opt",
        qemu_bin="qemu",
        machine="pc",
        cpu="cortex-a15",
        memory="512M",
        extra_args="-d guest_errors",
        kernel="kernel",
        rootfs="rootfs")
    args = q.get_qemu_base_args()

    assert args[args.index("-machine") + 1] == "pc"
    assert args[args.index("-cpu") + 1] == "cortex-a15"
    assert args[args.index("-d") + 1] == "guest_errors"

def test_qemu_base_args_defaults(qemu_target, qemu_mock):
    q = QEMUDriver(
        qemu_target,
        "qemu_default",
        qemu_bin="qemu",
        memory="512M",
        kernel="kernel",
        rootfs="rootfs")
    args = q.get_qemu_base_args()

    assert "-machine" not in args
    assert "-cpu" not in args

def test_qemu_extra_args_append_rejected(qemu_target, qemu_mock):
    q = QEMUDriver(
        qemu_target,
        "qemu_append",
        qemu_bin="qemu",
        memory="512M",
        extra_args="-append root=/dev/foo",
        kernel="kernel",
        rootfs="rootfs")
    with pytest.raises(ExecutionError):
        q.get_qemu_base_args()

def test_qemu_get_qemu_base_args_disk(qemu_target, qemu_driver):
    qemu_driver.disk = 'disk'
    supported_machines = ['vexpress-a9', 'pc', 'q35', 'virt']
    for machine in supported_machines:
        qemu_driver.machine = machine
        qemu_driver.get_qemu_base_args()
        qemu_driver.machine = machine + ',option=value'
        qemu_driver.get_qemu_base_args()

def test_qemu_activate_deactivate(qemu_target, qemu_driver, qemu_qmp_mock):
    qemu_target.activate(qemu_driver)

    qemu_driver.monitor_command("info")
    qemu_qmp_mock.assert_called_once()
    qemu_qmp_mock.return_value.execute.assert_called_with("info", {})

    qemu_target.deactivate(qemu_driver)

def test_qemu_activate_uses_qmp_unix_socket(qemu_target, qemu_driver, qemu_qmp_mock, qemu_mock):
    qemu_target.activate(qemu_driver)

    qemu_cmd = qemu_mock.call_args[0][0]
    assert qemu_cmd[qemu_cmd.index("-qmp") + 1].startswith("unix:")
    assert "stdio" not in qemu_cmd

    qemu_target.deactivate(qemu_driver)

def test_qemu_on_off(qemu_target, qemu_driver):
    qemu_target.activate(qemu_driver)

    qemu_driver.on()
    qemu_driver.off()

    qemu_target.deactivate(qemu_driver)

def test_qemu_read_write(qemu_target, qemu_driver):
    qemu_target.activate(qemu_driver)

    qemu_driver.on()
    qemu_driver.read()
    qemu_driver.read(max_size=10)
    qemu_driver.write(b'abc')

    qemu_target.deactivate(qemu_driver)

def test_qemu_port_forwarding(qemu_target, qemu_driver, qemu_mock):
    qemu_target.activate(qemu_driver)

    qemu_driver.on()
    qemu_driver.add_port_forward('tcp', '127.0.0.1', 8080, '127.0.0.1', 80)
    assert ('tcp', '127.0.0.1', 8080, '') in qemu_driver._forwarded_ports.keys()
    qemu_driver.remove_port_forward('tcp', '127.0.0.1', 8080)
    assert qemu_driver._forwarded_ports == {}

    qemu_target.deactivate(qemu_driver)

def test_qemu_port_forwarding_with_netdev(qemu_target, qemu_driver, qemu_mock):
    qemu_target.activate(qemu_driver)

    qemu_driver.on()
    qemu_driver.add_port_forward('tcp', '127.0.0.1', 8080, '127.0.0.1', 80, netdev='netdev0')
    assert ('tcp', '127.0.0.1', 8080, 'netdev0') in qemu_driver._forwarded_ports.keys()
    qemu_driver.remove_port_forward('tcp', '127.0.0.1', 8080, netdev='netdev0')
    assert qemu_driver._forwarded_ports == {}

    qemu_target.deactivate(qemu_driver)

def test_qemu_external_qmp_socket(qemu_target, mocker):
    popen_mock = mocker.patch('subprocess.Popen')
    socket_mock = mocker.patch('socket.socket')
    qmp_mock = mocker.patch('labgrid.driver.qemudriver.QMPMonitor')
    qmp_mock.return_value.execute.return_value = {"status": "running", "running": True}

    q = QEMUDriver(
        qemu_target,
        "qemu_ext",
        qemu_bin="qemu",
        memory="512M",
        qmp_socket="/tmp/vm-qmp.sock",
        serial_socket="/tmp/vm-serial.sock")
    qemu_target.activate(q)

    assert not popen_mock.called
    socket_mock.return_value.connect.assert_any_call("/tmp/vm-qmp.sock")
    socket_mock.return_value.connect.assert_any_call("/tmp/vm-serial.sock")
    qmp_mock.return_value.execute.assert_any_call("query-status", {})
    assert q.status == 1

    q.off()
    qmp_mock.return_value.execute.assert_any_call("stop", {})
    qmp_mock.return_value.execute.assert_any_call("system_reset", {})

    qemu_target.deactivate(q)
    executed = [c.args[0] for c in qmp_mock.return_value.execute.call_args_list]
    assert "quit" not in executed

def test_qemu_external_serial_socket(qemu_target, mocker):
    mocker.patch('subprocess.Popen')
    socket_mock = mocker.patch('socket.socket')
    qmp_mock = mocker.patch('labgrid.driver.qemudriver.QMPMonitor')
    qmp_mock.return_value.execute.return_value = {"status": "paused", "running": False}

    q = QEMUDriver(
        qemu_target,
        "qemu_ext_serial",
        qemu_bin="qemu",
        memory="512M",
        qmp_socket="/tmp/vm-qmp.sock",
        serial_socket="/tmp/vm-serial.sock")
    qemu_target.activate(q)

    assert q.status == 0
    connects = [c.args[0] for c in socket_mock.return_value.connect.call_args_list]
    assert connects == ["/tmp/vm-qmp.sock", "/tmp/vm-serial.sock"]

    qemu_target.deactivate(q)

def test_qemu_socket_args_must_be_set_together(qemu_target):
    with pytest.raises(ExecutionError):
        QEMUDriver(
            qemu_target,
            "qemu_bad1",
            qemu_bin="qemu",
            memory="512M",
            serial_socket="/tmp/vm-serial.sock").on_activate()
    with pytest.raises(ExecutionError):
        QEMUDriver(
            qemu_target,
            "qemu_bad2",
            qemu_bin="qemu",
            memory="512M",
            qmp_socket="/tmp/vm-qmp.sock").on_activate()
