"""A small "Opening Offline Studio" window that appears before Qt and the rest of the app are loaded.

On a computer that has never run the app, Windows checks every program file the first time it is read, so the first
start can take many seconds with nothing on screen (owner, second laptop, 2026-12-15). This window uses only the Win32
API through ctypes: it needs none of the files that are still being loaded. It runs on its own thread, never takes the
keyboard, and closes when the main window shows, when the app exits, or after LIMIT_S. Any failure means no splash.
"""
import sys
import threading

WIDTH, HEIGHT = 340, 150
LIMIT_S = 120
TITLE, NOTE = 'Offline Studio', 'Opening… the first start takes longest'
_STATE = {'hwnd': None, 'closed': False, 'thread': None, 'keep': None}
_LOCK = threading.Lock()


def show(icon_path=''):
    """Start the splash. Returns True when its thread was started."""
    if sys.platform != 'win32' or _STATE['thread'] is not None:
        return False
    thread = threading.Thread(target=_run, args=(str(icon_path),), name='startup-splash', daemon=True)
    _STATE['thread'] = thread
    thread.start()
    return True


def close():
    """Close the splash from any thread; safe to call twice, or when it never appeared."""
    with _LOCK:
        _STATE['closed'] = True
        hwnd = _STATE['hwnd']
    if hwnd:
        import ctypes
        from ctypes import wintypes
        post = ctypes.WinDLL('user32').PostMessageW
        post.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        post(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def _run(icon_path):
    try:
        _window(icon_path)
    except Exception:
        pass  # only a courtesy window: the app opens the same without it
    finally:
        with _LOCK:
            _STATE['hwnd'] = None


def _window(icon_path):
    import ctypes
    from ctypes import wintypes as w
    user, gdi, kernel = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32'), ctypes.WinDLL('kernel32')
    LRESULT = ctypes.c_ssize_t
    PROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    class WndClass(ctypes.Structure):
        _fields_ = [('style', w.UINT), ('proc', PROC), ('extra', ctypes.c_int), ('wndextra', ctypes.c_int),
                    ('instance', w.HINSTANCE), ('icon', w.HICON), ('cursor', w.HANDLE), ('brush', w.HBRUSH),
                    ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]

    class Paint(ctypes.Structure):
        _fields_ = [('hdc', w.HDC), ('erase', w.BOOL), ('rect', w.RECT), ('restore', w.BOOL), ('update', w.BOOL),
                    ('reserved', ctypes.c_byte * 32)]

    def declare(function, result, *args):
        function.restype, function.argtypes = result, list(args)
        return function

    default = declare(user.DefWindowProcW, LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    create = declare(user.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                     ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
    load_image = declare(user.LoadImageW, w.HANDLE, w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
    begin = declare(user.BeginPaint, w.HDC, w.HWND, ctypes.POINTER(Paint))
    end = declare(user.EndPaint, w.BOOL, w.HWND, ctypes.POINTER(Paint))
    draw_icon = declare(user.DrawIconEx, w.BOOL, w.HDC, ctypes.c_int, ctypes.c_int, w.HICON, ctypes.c_int, ctypes.c_int,
                        w.UINT, w.HBRUSH, w.UINT)
    draw_text = declare(user.DrawTextW, ctypes.c_int, w.HDC, w.LPCWSTR, ctypes.c_int, ctypes.POINTER(w.RECT), w.UINT)
    font = declare(gdi.CreateFontW, w.HFONT, *([ctypes.c_int] * 5), *([w.DWORD] * 8), w.LPCWSTR)
    select = declare(gdi.SelectObject, w.HGDIOBJ, w.HDC, w.HGDIOBJ)
    colour = declare(gdi.SetTextColor, w.COLORREF, w.HDC, w.COLORREF)
    background = declare(gdi.SetBkMode, ctypes.c_int, w.HDC, ctypes.c_int)
    brush = declare(gdi.CreateSolidBrush, w.HBRUSH, w.COLORREF)
    module = declare(kernel.GetModuleHandleW, w.HMODULE, w.LPCWSTR)(None)
    destroy = declare(user.DestroyWindow, w.BOOL, w.HWND)
    timer = declare(user.SetTimer, ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, w.LPVOID)
    show_window = declare(user.ShowWindow, w.BOOL, w.HWND, ctypes.c_int)
    update = declare(user.UpdateWindow, w.BOOL, w.HWND)
    get = declare(user.GetMessageW, ctypes.c_int, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
    dispatch = declare(user.DispatchMessageW, LRESULT, ctypes.POINTER(w.MSG))

    icon = load_image(None, icon_path, 1, 48, 48, 0x10) if icon_path else None  # IMAGE_ICON, LR_LOADFROMFILE
    title_font = font(-20, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, 'Segoe UI')
    note_font = font(-13, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, 'Segoe UI')

    def paint(hwnd):
        info = Paint()
        dc = begin(hwnd, ctypes.byref(info))
        background(dc, 1)
        if icon:
            draw_icon(dc, (WIDTH - 48) // 2, 20, icon, 48, 48, 0, None, 3)
        for text, face, shade, top in ((TITLE, title_font, 0xF2F2F2, 78), (NOTE, note_font, 0xA8A8A8, 108)):
            old = select(dc, face)
            colour(dc, shade)
            draw_text(dc, text, -1, ctypes.byref(w.RECT(0, top, WIDTH, top + 28)), 0x25)  # centre, middle, one line
            select(dc, old)
        end(hwnd, ctypes.byref(info))

    def handle(hwnd, message, wparam, lparam):
        if message == 0x000F:
            paint(hwnd)
            return 0
        if message in (0x0010, 0x0113):  # WM_CLOSE, or WM_TIMER once LIMIT_S has passed
            destroy(hwnd)
            return 0
        if message == 0x0002:
            user.PostQuitMessage(0)
            return 0
        return default(hwnd, message, wparam, lparam)

    proc = PROC(handle)
    _STATE['keep'] = proc  # Windows calls it for as long as the window exists
    cls = WndClass(proc=proc, instance=module, brush=brush(0x000000), name='OfflineStudioSplash')
    declare(user.RegisterClassW, w.ATOM, ctypes.POINTER(WndClass))(ctypes.byref(cls))
    left = (user.GetSystemMetrics(0) - WIDTH) // 2
    top = (user.GetSystemMetrics(1) - HEIGHT) // 2
    # Tool window that never takes focus, popup with a thin border.
    hwnd = create(0x08000080, 'OfflineStudioSplash', TITLE, 0x80800000, left, top, WIDTH, HEIGHT, None, None, module, None)
    if not hwnd:
        return
    with _LOCK:
        _STATE['hwnd'] = hwnd
        closed = _STATE['closed']
    if closed:
        destroy(hwnd)
    else:
        timer(hwnd, 1, LIMIT_S * 1000, None)
        show_window(hwnd, 4)  # SW_SHOWNOACTIVATE
        update(hwnd)
    message = w.MSG()
    while get(ctypes.byref(message), None, 0, 0) > 0:
        dispatch(ctypes.byref(message))
