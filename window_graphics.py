"""Which graphics chip draws the window, and what happens when that chip drops out.

Windows hands the app its strongest card, the same one the AI models fill to the last megabyte. The browser part of
the window then loses drawn pieces (torn photos, black areas, missing rows, 2026-12-17), and a driver reset caused by
the models or by waking from sleep takes the window down with it ("Device loss detected in Present()", then a crash
in d3d11.dll on the next resize). So on a PC with two chips the window is drawn by the other one. With one chip the
models leave it more room (``reserve_mb``). If the window's chip is lost anyway the app starts again by itself.
"""
import ctypes
import logging
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes

logger = logging.getLogger('offline_gpt')
ADAPTER_ENV = 'QT_D3D_ADAPTER_INDEX'
WAIT_ARG = '--after-window-loss='
SOFTWARE_ARG = '--software-window'
MODEL_CARD_MB = 3000       # a card with this much memory of its own is one the models are loaded on
SHARED_RESERVE_MB = 384    # one chip for both: extra megabytes the chat model leaves free for the window
SECOND_LOSS_S = 300
_LOSS = re.compile(r'Device loss detected|0x887a000[567]|DXGI_ERROR_DEVICE_(REMOVED|HUNG|RESET)', re.I)
_state = {'own_chip': None, 'recovering': False}


class _Desc(ctypes.Structure):
    _fields_ = [('name', wintypes.WCHAR * 128), ('vendor', wintypes.UINT), ('device', wintypes.UINT), ('subsys', wintypes.UINT),
                ('revision', wintypes.UINT), ('video', ctypes.c_size_t), ('system', ctypes.c_size_t), ('shared', ctypes.c_size_t),
                ('luid_low', wintypes.DWORD), ('luid_high', wintypes.LONG), ('flags', wintypes.UINT)]


def _method(obj, index, *types):
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[index])


def adapters():
    """[{index, name, vendor, video_mb, software}] in the order Windows (and Qt) number them; [] when unknown."""
    if sys.platform != 'win32':
        return []
    found = []
    factory = ctypes.c_void_p()
    iid = (ctypes.c_ubyte * 16).from_buffer_copy(bytes.fromhex('78ae0a776ff2ba4da829253c83d1b387'))  # IDXGIFactory1
    if ctypes.WinDLL('dxgi').CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) < 0 or not factory:
        return []
    try:
        for index in range(16):
            adapter = ctypes.c_void_p()
            if _method(factory, 12, wintypes.UINT, ctypes.c_void_p)(factory, index, ctypes.byref(adapter)) < 0 or not adapter:
                break
            try:
                desc = _Desc()
                if _method(adapter, 10, ctypes.c_void_p)(adapter, ctypes.byref(desc)) >= 0:
                    found.append({'index': index, 'name': desc.name, 'vendor': desc.vendor, 'video_mb': desc.video >> 20,
                                  'software': bool(desc.flags & 2) or desc.vendor == 0x1414})
            finally:
                _method(adapter, 2)(adapter)
    finally:
        _method(factory, 2)(factory)
    return found


def choose(found):
    """The adapter index that should draw the window, or None to leave it to Windows."""
    real = [a for a in found if not a['software']]
    if len(real) < 2:
        return None
    models = max(real, key=lambda a: a['video_mb'])
    if models['video_mb'] < MODEL_CARD_MB:
        return None
    others = [a for a in real if a['index'] != models['index'] and (a['vendor'], a['name']) != (models['vendor'], models['name'])]
    return min(others, key=lambda a: (a['video_mb'], a['index']))['index'] if others else None


def prepare(environ=os.environ, find=adapters, argv=None):
    """Before QApplication: put the window on the chip the models do not use. Returns the chosen index or None."""
    argv = sys.argv if argv is None else argv
    if SOFTWARE_ARG in argv:  # the chip was lost twice in a row: draw without one
        environ['QT_QUICK_BACKEND'] = 'software'
        environ['QTWEBENGINE_CHROMIUM_FLAGS'] = (environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '') + ' --disable-gpu').strip()
        _state['own_chip'] = True
        return None
    if environ.get(ADAPTER_ENV, '').strip():
        _state['own_chip'] = True
        return None
    try:
        found = find()
        index = choose(found)
    except Exception:
        logger.warning('Graphics chips could not be listed; Windows picks the one that draws the window', exc_info=True)
        return None
    _state['own_chip'] = index is not None
    if index is None:
        return None
    environ[ADAPTER_ENV] = str(index)
    logger.info('The window is drawn by %s; the models use the other card', next(a['name'] for a in found if a['index'] == index))
    return index


def reserve_mb():
    """Extra graphics memory a model must leave free because the window is drawn by the same chip."""
    return SHARED_RESERVE_MB if _state['own_chip'] is False else 0


def is_loss(message):
    return bool(_LOSS.search(str(message or '')))


def watch(on_loss):
    """Calls on_loss() once, on the main thread, when Qt reports that the window's chip is gone."""
    from PySide6.QtCore import QCoreApplication, QTimer, qInstallMessageHandler
    previous = None

    def messages(mode, context, message):
        if not _state['recovering'] and is_loss(message):
            _state['recovering'] = True
            # Qt can crash in the very call that prints this ("Device loss detected in ResizeBuffers()", then an access
            # violation, 2026-12-17), so the new copy is started here and now; it waits until this process has ended.
            try:
                start_again()
            except Exception:
                logger.exception('The window could not be opened again')
                _state['recovering'] = False
            else:
                QTimer.singleShot(0, QCoreApplication.instance(), on_loss)
        if previous:
            previous(mode, context, message)
        elif sys.stderr is not None:
            try:
                sys.stderr.write(str(message) + '\n')
            except Exception:
                return
    previous = qInstallMessageHandler(messages)
    return messages


def restart_command(argv, frozen, executable, pid, now, since=None):
    """The command that opens the app again once this one is gone; without the graphics chip on a second loss."""
    kept = [a for a in argv[1:] if not a.startswith(WAIT_ARG) and a != SOFTWARE_ARG and a != '--minimized']
    again = last_loss(argv)
    command = [executable, *([] if frozen else [argv[0]]), *kept, f'{WAIT_ARG}{pid},{int(now)}']
    if again and now - again < SECOND_LOSS_S:
        command.append(SOFTWARE_ARG)
    return command


def last_loss(argv):
    for arg in argv:
        if arg.startswith(WAIT_ARG):
            try:
                return int(arg[len(WAIT_ARG):].split(',')[1])
            except (IndexError, ValueError):
                return None
    return None


def start_again():
    """Starts the replacement; it waits for this process to end before it opens the data."""
    environ = {k: v for k, v in os.environ.items() if k not in (ADAPTER_ENV, 'QT_QUICK_BACKEND', '_MEIPASS2', '_PYI_APPLICATION_HOME_DIR')}
    environ['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    command = restart_command(sys.argv, getattr(sys, 'frozen', False), sys.executable, os.getpid(), time.time())
    logger.warning('The graphics chip that draws the window was reset; opening the window again')
    return subprocess.Popen(command, env=environ, close_fds=True, creationflags=0x00000008 | 0x00000200)


def wait_for_previous(argv=None, timeout_s=25):
    """In the replacement: wait until the instance that lost its window has ended."""
    for arg in (sys.argv if argv is None else argv):
        if arg.startswith(WAIT_ARG) and sys.platform == 'win32':
            try:
                pid = int(arg[len(WAIT_ARG):].split(',')[0])
            except ValueError:
                return False
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.OpenProcess.restype = wintypes.HANDLE
            handle = kernel.OpenProcess(0x00100000, False, pid)
            if not handle:
                return True
            try:
                return kernel.WaitForSingleObject(wintypes.HANDLE(handle), int(timeout_s * 1000)) == 0
            finally:
                kernel.CloseHandle(wintypes.HANDLE(handle))
    return True
