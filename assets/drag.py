"""Start a Wayland drag of the given files while the mouse button is still held.

The button was pressed on the terminal's surface, not ours, so we have no valid
serial for wl_data_device.start_drag. Hyprland does not check it; compositors
that do will refuse the drag.
"""
import argparse
import ctypes
import os
import socket
import struct
import sys
from pathlib import Path

DISPLAY, REGISTRY, SYNC, COMPOSITOR, SEAT, MANAGER, SHM, SURFACE, ICON, SOURCE, DEVICE, POOL, BUFFER = range(1, 14)
MIME = "text/uri-list"
COPY = 1

parser = argparse.ArgumentParser()
for option in ("font", "label", "fg", "bg", "border"):
    parser.add_argument(f"--{option}", required=True)
parser.add_argument("files", nargs="+")
args = parser.parse_args()

files = [p for p in map(os.path.abspath, args.files) if os.path.exists(p)]
if not files:
    sys.exit("no local files to drag")
uris = "".join(Path(p).as_uri() + "\r\n" for p in files).encode()

sock = socket.socket(socket.AF_UNIX)
sock.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ.get("WAYLAND_DISPLAY", "wayland-0")))


def u32(n):
    return struct.pack("=I", n)


def string(s):
    b = s.encode() + b"\0"
    return u32(len(b)) + b.ljust(-len(b) // 4 * -4, b"\0")


def send(obj, opcode, *fields):
    body = b"".join(fields)
    sock.sendall(struct.pack("=IHH", obj, opcode, len(body) + 8) + body)


def draw_label(text):
    """Draw the label shown next to the cursor: (width, height, stride, pixels)."""
    ptr, dbl, num = ctypes.c_void_p, ctypes.c_double, ctypes.c_int
    pangocairo, pango = ctypes.CDLL("libpangocairo-1.0.so.0"), ctypes.CDLL("libpango-1.0.so.0")
    cairo = ctypes.CDLL("libcairo.so.2")

    def call(lib, name, *params, result=None):
        fn = getattr(lib, name)
        fn.restype = result
        return fn(*params)

    def paint(cr, color):
        rgb = [dbl(int(color[i : i + 2], 16) / 255) for i in (1, 3, 5)]
        call(cairo, "cairo_set_source_rgb", cr, *rgb)

    def canvas(w, h):
        surface = ptr(call(cairo, "cairo_image_surface_create", num(0), num(w), num(h), result=ptr))
        cr = ptr(call(cairo, "cairo_create", surface, result=ptr))
        layout = ptr(call(pangocairo, "pango_cairo_create_layout", cr, result=ptr))
        font = ptr(call(pango, "pango_font_description_from_string", args.font.encode(), result=ptr))
        call(pango, "pango_layout_set_font_description", layout, font)
        call(pango, "pango_layout_set_text", layout, text.encode("utf-8", "replace"), num(-1))
        return surface, cr, layout

    # Measure the text, then draw at that size. The top-left gap makes room for the cursor.
    gap, pad_x, pad_y = 14, 12, 7
    tw, th = num(), num()
    call(pango, "pango_layout_get_pixel_size", canvas(1, 1)[2], ctypes.byref(tw), ctypes.byref(th))
    w, h = gap + tw.value + 2 * pad_x, gap + th.value + 2 * pad_y
    surface, cr, layout = canvas(w, h)

    call(cairo, "cairo_rectangle", cr, dbl(gap + 1), dbl(gap + 1), dbl(w - gap - 2), dbl(h - gap - 2))
    paint(cr, args.bg)
    call(cairo, "cairo_fill_preserve", cr)
    paint(cr, args.border)
    call(cairo, "cairo_set_line_width", cr, dbl(2))
    call(cairo, "cairo_stroke", cr)
    call(cairo, "cairo_move_to", cr, dbl(gap + pad_x), dbl(gap + pad_y))
    paint(cr, args.fg)
    call(pangocairo, "pango_cairo_show_layout", cr, layout)
    call(cairo, "cairo_surface_flush", surface)

    stride = call(cairo, "cairo_image_surface_get_stride", surface, result=num)
    data = call(cairo, "cairo_image_surface_get_data", surface, result=ptr)
    return w, h, stride, ctypes.string_at(data, stride * h)


def show_label():
    name = os.path.basename(files[0])
    if len(name) > 40:
        name = name[:24] + "…" + name[-15:]
    w, h, stride, pixels = draw_label(name if len(files) == 1 else args.label.replace("%d", str(len(files))))
    fd = os.memfd_create("drag-label")
    os.write(fd, pixels)
    body = u32(POOL) + u32(len(pixels))
    # create_pool carries the memfd next to the message.
    socket.send_fds(sock, [struct.pack("=IHH", SHM, 0, len(body) + 8) + body], [fd])
    os.close(fd)
    send(POOL, 0, u32(BUFFER), u32(0), u32(w), u32(h), u32(stride), u32(0))  # create_buffer, ARGB8888
    send(ICON, 1, u32(BUFFER), u32(0), u32(0))  # attach
    send(ICON, 2, u32(0), u32(0), u32(w), u32(h))  # damage
    send(ICON, 6)  # commit


def events():
    buf, fds = b"", []
    while True:
        data, new, _, _ = socket.recv_fds(sock, 65536, 8)
        if not data:
            return
        buf, fds = buf + data, fds + new
        while len(buf) >= 8 and len(buf) >= (size := struct.unpack_from("=H", buf, 6)[0]):
            obj, opcode = struct.unpack_from("=IH", buf)
            body, buf = buf[8:size], buf[size:]
            fd = fds.pop(0) if (obj, opcode) == (SOURCE, 1) else None
            yield obj, opcode, body, fd


send(DISPLAY, 1, u32(REGISTRY))  # get_registry
send(DISPLAY, 0, u32(SYNC))  # sync
globals_ = {}

for obj, opcode, body, fd in events():
    if (obj, opcode) == (REGISTRY, 0):  # global
        name, length = struct.unpack_from("=II", body)
        globals_.setdefault(body[8 : 7 + length].decode(), name)
    elif (obj, opcode) == (SYNC, 0):  # done: every global is known
        # New ids must be allocated in order, or the compositor disconnects us.
        for new_id, interface, version in (
            (COMPOSITOR, "wl_compositor", 1),
            (SEAT, "wl_seat", 1),
            (MANAGER, "wl_data_device_manager", 3),
            (SHM, "wl_shm", 1),
        ):
            send(REGISTRY, 0, u32(globals_[interface]), string(interface), u32(version), u32(new_id))  # bind
        send(COMPOSITOR, 0, u32(SURFACE))  # create_surface
        send(COMPOSITOR, 0, u32(ICON))  # create_surface
        send(MANAGER, 0, u32(SOURCE))  # create_data_source
        send(SOURCE, 0, string(MIME))  # offer
        send(SOURCE, 2, u32(COPY))  # set_actions
        send(MANAGER, 1, u32(DEVICE), u32(SEAT))  # get_data_device
        send(DEVICE, 0, u32(SOURCE), u32(SURFACE), u32(ICON), u32(0))  # start_drag, serial 0
        try:
            show_label()
        except (OSError, AttributeError, ValueError) as e:  # the drag works without a label
            print("cannot draw the label:", e, file=sys.stderr)
    elif (obj, opcode) == (SOURCE, 1):  # send: the target wants the file list
        try:
            with open(fd, "wb") as pipe:
                pipe.write(uris)
        except BrokenPipeError:
            pass
    elif (obj, opcode) == (SOURCE, 3):  # dnd_drop_performed: do not hang if the target never finishes
        sock.settimeout(60)
    elif (obj, opcode) in ((SOURCE, 2), (SOURCE, 4)):  # cancelled / finished
        break
    elif (obj, opcode) == (DISPLAY, 0):  # error
        sys.exit(f"wayland error: {body!r}")
