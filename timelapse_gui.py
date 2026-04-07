import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import subprocess
import os
import io
import sys
import shutil
import tempfile
import threading
import glob
from datetime import datetime
from PIL import Image, ImageTk, ImageChops, ImageFilter


class RuntimeEnv:
    """
    Platform abstraction for running ffmpeg/exiftool commands.
    Supports Windows+WSL2, macOS, Linux, and Windows native (with Git Bash).
    """

    def __init__(self):
        self.mode = self._detect_mode()
        self.tmp = self._detect_tmp()

    def _detect_mode(self):
        if sys.platform == 'win32':
            try:
                r = subprocess.run(["wsl", "echo", "ok"],
                                   capture_output=True, text=True, timeout=5)
                if r.returncode == 0:
                    return 'wsl'
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
            return 'win'
        return 'unix'  # macOS and Linux

    def _detect_tmp(self):
        if self.mode == 'wsl':
            return '/tmp'
        return tempfile.gettempdir().replace('\\', '/')

    def _shell_exe(self):
        """Shell executable for non-WSL platforms."""
        if self.mode == 'unix':
            return '/bin/bash'
        # Windows native: prefer Git Bash for Unix command compatibility
        bash = shutil.which('bash')
        return bash  # None falls back to cmd.exe via shell=True

    def run(self, cmd, **kwargs):
        if self.mode == 'wsl':
            return subprocess.run(["wsl", "bash", "-c", cmd], **kwargs)
        exe = self._shell_exe()
        if exe:
            return subprocess.run([exe, "-c", cmd], **kwargs)
        return subprocess.run(cmd, shell=True, **kwargs)

    def popen(self, cmd, **kwargs):
        if self.mode == 'wsl':
            return subprocess.Popen(["wsl", "bash", "-c", cmd], **kwargs)
        exe = self._shell_exe()
        if exe:
            return subprocess.Popen([exe, "-c", cmd], **kwargs)
        return subprocess.Popen(cmd, shell=True, **kwargs)

    def to_path(self, path):
        """Convert a local filesystem path for use in shell commands."""
        if self.mode == 'wsl':
            p = path.replace("\\", "/")
            if len(p) >= 2 and p[1] == ':':
                p = f"/mnt/{p[0].lower()}{p[2:]}"
            return p
        return path.replace("\\", "/")

    def open_folder(self, path):
        if sys.platform == 'win32':
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.run(["open", path])
        else:
            subprocess.run(["xdg-open", path])

    def default_camera_path(self):
        if sys.platform == 'win32':
            return r"D:\DCIM\100EOSR5"
        elif sys.platform == 'darwin':
            return "/Volumes/CANONEOSR5/DCIM/100EOSR5"
        return "/media/CANONEOSR5/DCIM/100EOSR5"


class RangeSlider(tk.Canvas):
    """A double-thumb slider for selecting a range"""

    def __init__(self, parent, from_=0, to=100, command=None, **kwargs):
        self.width = kwargs.pop('width', 350)
        self.height = kwargs.pop('height', 40)
        super().__init__(parent, width=self.width, height=self.height,
                         highlightthickness=0, **kwargs)

        self.min_val = from_
        self.max_val = to
        self.command = command

        # Current values
        self.low = from_
        self.high = to

        # Slider geometry
        self.track_y = self.height // 2
        self.track_height = 4
        self.thumb_radius = 8
        self.margin = 15  # margin for thumb at edges

        # Dragging state
        self.dragging = None  # 'low', 'high', or None

        # Draw elements
        self._draw()

        # Bind events
        self.bind('<Button-1>', self._on_click)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)

    def _val_to_x(self, val):
        """Convert a value to x coordinate"""
        track_width = self.width - 2 * self.margin
        ratio = (val - self.min_val) / max(1, self.max_val - self.min_val)
        return self.margin + ratio * track_width

    def _x_to_val(self, x):
        """Convert x coordinate to value"""
        track_width = self.width - 2 * self.margin
        ratio = (x - self.margin) / track_width
        ratio = max(0, min(1, ratio))
        return int(self.min_val + ratio * (self.max_val - self.min_val))

    def _draw(self):
        self.delete('all')

        track_left = self.margin
        track_right = self.width - self.margin

        # Background track
        self.create_rectangle(
            track_left, self.track_y - self.track_height // 2,
            track_right, self.track_y + self.track_height // 2,
            fill='#cccccc', outline=''
        )

        # Selected range track
        low_x = self._val_to_x(self.low)
        high_x = self._val_to_x(self.high)
        self.create_rectangle(
            low_x, self.track_y - self.track_height // 2,
            high_x, self.track_y + self.track_height // 2,
            fill='#4a90d9', outline=''
        )

        # Low thumb
        self.create_oval(
            low_x - self.thumb_radius, self.track_y - self.thumb_radius,
            low_x + self.thumb_radius, self.track_y + self.thumb_radius,
            fill='#2d6cb5', outline='white', width=2, tags='low_thumb'
        )

        # High thumb
        self.create_oval(
            high_x - self.thumb_radius, self.track_y - self.thumb_radius,
            high_x + self.thumb_radius, self.track_y + self.thumb_radius,
            fill='#2d6cb5', outline='white', width=2, tags='high_thumb'
        )

        # Labels
        self.create_text(low_x, self.track_y - 18, text=str(self.low),
                        font=('', 8), fill='#333')
        self.create_text(high_x, self.track_y + 18, text=str(self.high),
                        font=('', 8), fill='#333')

    def _on_click(self, event):
        low_x = self._val_to_x(self.low)
        high_x = self._val_to_x(self.high)

        # Check if clicking on a thumb
        if abs(event.x - low_x) <= self.thumb_radius + 5:
            self.dragging = 'low'
        elif abs(event.x - high_x) <= self.thumb_radius + 5:
            self.dragging = 'high'
        else:
            # Click on track - move nearest thumb
            if abs(event.x - low_x) < abs(event.x - high_x):
                self.dragging = 'low'
            else:
                self.dragging = 'high'
            self._on_drag(event)

    def _on_drag(self, event):
        if not self.dragging:
            return

        new_val = self._x_to_val(event.x)

        if self.dragging == 'low':
            # Low thumb can't go past high thumb
            new_val = min(new_val, self.high)
            new_val = max(new_val, self.min_val)
            self.low = new_val
        else:
            # High thumb can't go below low thumb
            new_val = max(new_val, self.low)
            new_val = min(new_val, self.max_val)
            self.high = new_val

        self._draw()

        if self.command:
            self.command(self.low, self.high)

    def _on_release(self, event):
        self.dragging = None

    def set_range(self, from_, to):
        """Update the slider range"""
        self.min_val = from_
        self.max_val = to
        self.low = from_
        self.high = to
        self._draw()

    def get(self):
        """Get current low and high values"""
        return self.low, self.high

    def set(self, low, high):
        """Set current values"""
        self.low = max(self.min_val, min(low, self.max_val))
        self.high = max(self.min_val, min(high, self.max_val))
        if self.low > self.high:
            self.low, self.high = self.high, self.low
        self._draw()


class CropWindow:
    """Window for visually selecting a crop region"""

    # Aspect ratio presets: name -> (width, height) ratio
    ASPECT_RATIOS = {
        "Free": None,
        "16:9": (16, 9),
        "9:16": (9, 16),
        "4:3": (4, 3),
        "3:4": (3, 4),
        "1:1": (1, 1),
        "21:9": (21, 9),
    }

    # Resolution presets: name -> (width, height) in pixels
    RESOLUTION_PRESETS = {
        "None": None,
        "4K (3840x2160)": (3840, 2160),
        "2K (2560x1440)": (2560, 1440),
        "1080p (1920x1080)": (1920, 1080),
        "720p (1280x720)": (1280, 720),
        "4K Vertical": (2160, 3840),
        "1080p Vertical": (1080, 1920),
    }

    def __init__(self, parent, app):
        self.app = app
        self.window = tk.Toplevel(parent)
        self.window.title("Set Crop Region")
        self.window.transient(parent)
        self.window.grab_set()

        # Load image and store UNROTATED dimensions first
        self.original_image = Image.open(app.preview_image_path)
        self.unrotated_w, self.unrotated_h = self.original_image.size

        # Store rotation setting for coordinate transformation
        self.rotation = app.rotation_var.get()

        # Apply rotation to match the setting (for preview display)
        if self.rotation == "90 CW":
            self.original_image = self.original_image.transpose(Image.Transpose.ROTATE_270)
        elif self.rotation == "90 CCW":
            self.original_image = self.original_image.transpose(Image.Transpose.ROTATE_90)
        elif self.rotation == "180":
            self.original_image = self.original_image.transpose(Image.Transpose.ROTATE_180)

        # These are the ROTATED dimensions (what the user sees)
        self.orig_w, self.orig_h = self.original_image.size

        # Scale to fit in window (max 900x700 preview)
        max_preview_w, max_preview_h = 900, 700
        scale_w = max_preview_w / self.orig_w
        scale_h = max_preview_h / self.orig_h
        self.scale = min(scale_w, scale_h, 1.0)

        self.preview_w = int(self.orig_w * self.scale)
        self.preview_h = int(self.orig_h * self.scale)

        # Resize for preview
        preview_image = self.original_image.resize((self.preview_w, self.preview_h), Image.Resampling.LANCZOS)
        self.tk_image = ImageTk.PhotoImage(preview_image)

        # Control frame
        ctrl_frame = ttk.Frame(self.window)
        ctrl_frame.pack(pady=5)

        # Aspect ratio selector
        ttk.Label(ctrl_frame, text="Aspect:").pack(side="left", padx=5)
        self.aspect_var = tk.StringVar(value="Free")
        aspect_combo = ttk.Combobox(ctrl_frame, textvariable=self.aspect_var, width=8,
                                     values=list(self.ASPECT_RATIOS.keys()), state="readonly")
        aspect_combo.pack(side="left")
        aspect_combo.bind("<<ComboboxSelected>>", self.on_aspect_change)

        # Resolution preset selector
        ttk.Label(ctrl_frame, text="Snap to:").pack(side="left", padx=(15, 5))
        self.resolution_var = tk.StringVar(value="None")
        res_combo = ttk.Combobox(ctrl_frame, textvariable=self.resolution_var, width=14,
                                  values=list(self.RESOLUTION_PRESETS.keys()), state="readonly")
        res_combo.pack(side="left")
        res_combo.bind("<<ComboboxSelected>>", self.on_resolution_snap)

        # Canvas for image and crop rectangle
        self.canvas = tk.Canvas(self.window, width=self.preview_w, height=self.preview_h, cursor="cross")
        self.canvas.pack(padx=10, pady=10)
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_image)

        # Crop rectangle (start with existing or default to center 80%)
        if app.crop_region:
            # Stored coords are UNROTATED - transform to rotated for display
            ux, uy, uw, uh = app.crop_region
            if self.rotation == "90 CW":
                # unrotated -> rotated: (ux, uy, uw, uh) -> (unrot_h - uy - uh, ux, uh, uw)
                x = self.unrotated_h - uy - uh
                y = ux
                w = uh
                h = uw
            elif self.rotation == "90 CCW":
                # unrotated -> rotated: (ux, uy, uw, uh) -> (uy, unrot_w - ux - uw, uh, uw)
                x = uy
                y = self.unrotated_w - ux - uw
                w = uh
                h = uw
            elif self.rotation == "180":
                # unrotated -> rotated: (ux, uy, uw, uh) -> (unrot_w - ux - uw, unrot_h - uy - uh, uw, uh)
                x = self.unrotated_w - ux - uw
                y = self.unrotated_h - uy - uh
                w = uw
                h = uh
            else:
                x, y, w, h = ux, uy, uw, uh
            self.crop_x1 = int(x * self.scale)
            self.crop_y1 = int(y * self.scale)
            self.crop_x2 = int((x + w) * self.scale)
            self.crop_y2 = int((y + h) * self.scale)
        else:
            # Default to center 80%
            margin_x = int(self.preview_w * 0.1)
            margin_y = int(self.preview_h * 0.1)
            self.crop_x1 = margin_x
            self.crop_y1 = margin_y
            self.crop_x2 = self.preview_w - margin_x
            self.crop_y2 = self.preview_h - margin_y

        self.rect = self.canvas.create_rectangle(
            self.crop_x1, self.crop_y1, self.crop_x2, self.crop_y2,
            outline="red", width=2
        )

        # Drag handles (corners)
        self.handles = []
        self.handle_size = 10
        self._create_handles()

        # Bind mouse events
        self.dragging = None
        self.drag_start = None
        self.canvas.bind("<Button-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        # Info label
        self.info_var = tk.StringVar()
        self._update_info()
        ttk.Label(self.window, textvariable=self.info_var).pack(pady=5)

        # Buttons
        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="Apply", command=self.apply_crop).pack(side="left", padx=10)
        ttk.Button(btn_frame, text="Cancel", command=self.window.destroy).pack(side="left", padx=10)

        # Center window
        self.window.update_idletasks()
        win_w = self.window.winfo_width()
        win_h = self.window.winfo_height()
        screen_w = self.window.winfo_screenwidth()
        screen_h = self.window.winfo_screenheight()
        x = (screen_w - win_w) // 2
        y = (screen_h - win_h) // 2
        self.window.geometry(f"+{x}+{y}")

    def on_aspect_change(self, event=None):
        """When aspect ratio changes, adjust crop box to match"""
        ratio = self.ASPECT_RATIOS.get(self.aspect_var.get())
        if not ratio:
            return  # Free mode, no adjustment

        # Get current center and size
        cx = (self.crop_x1 + self.crop_x2) / 2
        cy = (self.crop_y1 + self.crop_y2) / 2
        current_w = self.crop_x2 - self.crop_x1
        current_h = self.crop_y2 - self.crop_y1

        target_ratio = ratio[0] / ratio[1]

        # Adjust to fit the aspect ratio, keeping area roughly the same
        if current_w / current_h > target_ratio:
            # Too wide, reduce width
            new_w = current_h * target_ratio
            new_h = current_h
        else:
            # Too tall, reduce height
            new_w = current_w
            new_h = current_w / target_ratio

        # Apply new dimensions centered
        self.crop_x1 = int(cx - new_w / 2)
        self.crop_y1 = int(cy - new_h / 2)
        self.crop_x2 = int(cx + new_w / 2)
        self.crop_y2 = int(cy + new_h / 2)

        # Clamp to bounds
        self._clamp_to_bounds()
        self._update_rect()

    def on_resolution_snap(self, event=None):
        """Snap crop box to a specific resolution preset"""
        res = self.RESOLUTION_PRESETS.get(self.resolution_var.get())
        if not res:
            return  # None selected

        target_w, target_h = res

        # Check if resolution fits in image
        if target_w > self.orig_w or target_h > self.orig_h:
            messagebox.showwarning("Resolution Too Large",
                f"Selected resolution ({target_w}x{target_h}) is larger than the image ({self.orig_w}x{self.orig_h}).\n\n"
                "The crop box will be set to the maximum size that fits.")
            # Scale down to fit
            scale = min(self.orig_w / target_w, self.orig_h / target_h)
            target_w = int(target_w * scale)
            target_h = int(target_h * scale)

        # Convert to preview coordinates
        preview_target_w = target_w * self.scale
        preview_target_h = target_h * self.scale

        # Center the crop box
        cx = self.preview_w / 2
        cy = self.preview_h / 2

        self.crop_x1 = int(cx - preview_target_w / 2)
        self.crop_y1 = int(cy - preview_target_h / 2)
        self.crop_x2 = int(cx + preview_target_w / 2)
        self.crop_y2 = int(cy + preview_target_h / 2)

        # Set aspect ratio to match
        aspect = target_w / target_h
        # Find matching aspect ratio or set to Free
        matched = False
        for name, ratio in self.ASPECT_RATIOS.items():
            if ratio and abs(ratio[0]/ratio[1] - aspect) < 0.01:
                self.aspect_var.set(name)
                matched = True
                break
        if not matched:
            self.aspect_var.set("Free")

        self._clamp_to_bounds()
        self._update_rect()

    def _create_handles(self):
        """Create corner handles for resizing"""
        for h in self.handles:
            self.canvas.delete(h)
        self.handles = []

        corners = [
            (self.crop_x1, self.crop_y1, "nw"),
            (self.crop_x2, self.crop_y1, "ne"),
            (self.crop_x1, self.crop_y2, "sw"),
            (self.crop_x2, self.crop_y2, "se"),
        ]
        for x, y, pos in corners:
            h = self.canvas.create_rectangle(
                x - self.handle_size//2, y - self.handle_size//2,
                x + self.handle_size//2, y + self.handle_size//2,
                fill="red", outline="white", tags=f"handle_{pos}"
            )
            self.handles.append(h)

    def _update_info(self):
        """Update the crop info display"""
        # Convert to original image coordinates
        x = int(self.crop_x1 / self.scale)
        y = int(self.crop_y1 / self.scale)
        w = int((self.crop_x2 - self.crop_x1) / self.scale)
        h = int((self.crop_y2 - self.crop_y1) / self.scale)
        # Make even for video encoding
        w = w - (w % 2)
        h = h - (h % 2)
        self.info_var.set(f"Crop: {w}x{h} at ({x}, {y})  |  Image: {self.orig_w}x{self.orig_h} (after rotation)")

    def _update_rect(self):
        """Update rectangle and handles position"""
        self.canvas.coords(self.rect, self.crop_x1, self.crop_y1, self.crop_x2, self.crop_y2)
        self._create_handles()
        self._update_info()

    def _clamp_to_bounds(self):
        """Ensure crop box stays within image bounds"""
        w = self.crop_x2 - self.crop_x1
        h = self.crop_y2 - self.crop_y1

        if self.crop_x1 < 0:
            self.crop_x1 = 0
            self.crop_x2 = w
        if self.crop_y1 < 0:
            self.crop_y1 = 0
            self.crop_y2 = h
        if self.crop_x2 > self.preview_w:
            self.crop_x2 = self.preview_w
            self.crop_x1 = self.preview_w - w
        if self.crop_y2 > self.preview_h:
            self.crop_y2 = self.preview_h
            self.crop_y1 = self.preview_h - h

    def _get_aspect_ratio(self):
        """Get current aspect ratio as w/h, or None if free"""
        ratio = self.ASPECT_RATIOS.get(self.aspect_var.get())
        if ratio:
            return ratio[0] / ratio[1]
        return None

    def on_mouse_down(self, event):
        """Handle mouse button press"""
        x, y = event.x, event.y
        hs = self.handle_size

        # Check if clicking on a handle
        if abs(x - self.crop_x1) < hs and abs(y - self.crop_y1) < hs:
            self.dragging = "nw"
        elif abs(x - self.crop_x2) < hs and abs(y - self.crop_y1) < hs:
            self.dragging = "ne"
        elif abs(x - self.crop_x1) < hs and abs(y - self.crop_y2) < hs:
            self.dragging = "sw"
        elif abs(x - self.crop_x2) < hs and abs(y - self.crop_y2) < hs:
            self.dragging = "se"
        elif self.crop_x1 < x < self.crop_x2 and self.crop_y1 < y < self.crop_y2:
            self.dragging = "move"
            self.drag_start = (x, y)
        else:
            self.dragging = None

    def on_mouse_drag(self, event):
        """Handle mouse drag"""
        if not self.dragging:
            return

        x = max(0, min(event.x, self.preview_w))
        y = max(0, min(event.y, self.preview_h))
        aspect = self._get_aspect_ratio()
        min_size = 20

        if self.dragging == "move":
            dx = x - self.drag_start[0]
            dy = y - self.drag_start[1]
            w = self.crop_x2 - self.crop_x1
            h = self.crop_y2 - self.crop_y1

            new_x1 = self.crop_x1 + dx
            new_y1 = self.crop_y1 + dy
            new_x2 = self.crop_x2 + dx
            new_y2 = self.crop_y2 + dy

            # Keep within bounds
            if new_x1 >= 0 and new_x2 <= self.preview_w:
                self.crop_x1 = new_x1
                self.crop_x2 = new_x2
            if new_y1 >= 0 and new_y2 <= self.preview_h:
                self.crop_y1 = new_y1
                self.crop_y2 = new_y2

            self.drag_start = (x, y)

        elif aspect:
            # Aspect ratio locked - resize maintaining ratio
            # Use the corner being dragged as anchor for opposite corner
            if self.dragging == "se":
                # Anchor is top-left, dragging bottom-right
                new_w = max(min_size, x - self.crop_x1)
                new_h = new_w / aspect
                if self.crop_y1 + new_h > self.preview_h:
                    new_h = self.preview_h - self.crop_y1
                    new_w = new_h * aspect
                self.crop_x2 = self.crop_x1 + new_w
                self.crop_y2 = self.crop_y1 + new_h
            elif self.dragging == "sw":
                # Anchor is top-right, dragging bottom-left
                new_w = max(min_size, self.crop_x2 - x)
                new_h = new_w / aspect
                if self.crop_y1 + new_h > self.preview_h:
                    new_h = self.preview_h - self.crop_y1
                    new_w = new_h * aspect
                self.crop_x1 = self.crop_x2 - new_w
                self.crop_y2 = self.crop_y1 + new_h
            elif self.dragging == "ne":
                # Anchor is bottom-left, dragging top-right
                new_w = max(min_size, x - self.crop_x1)
                new_h = new_w / aspect
                if self.crop_y2 - new_h < 0:
                    new_h = self.crop_y2
                    new_w = new_h * aspect
                self.crop_x2 = self.crop_x1 + new_w
                self.crop_y1 = self.crop_y2 - new_h
            elif self.dragging == "nw":
                # Anchor is bottom-right, dragging top-left
                new_w = max(min_size, self.crop_x2 - x)
                new_h = new_w / aspect
                if self.crop_y2 - new_h < 0:
                    new_h = self.crop_y2
                    new_w = new_h * aspect
                self.crop_x1 = self.crop_x2 - new_w
                self.crop_y1 = self.crop_y2 - new_h

        else:
            # Free aspect ratio - original behavior
            if self.dragging == "nw":
                self.crop_x1 = min(x, self.crop_x2 - min_size)
                self.crop_y1 = min(y, self.crop_y2 - min_size)
            elif self.dragging == "ne":
                self.crop_x2 = max(x, self.crop_x1 + min_size)
                self.crop_y1 = min(y, self.crop_y2 - min_size)
            elif self.dragging == "sw":
                self.crop_x1 = min(x, self.crop_x2 - min_size)
                self.crop_y2 = max(y, self.crop_y1 + min_size)
            elif self.dragging == "se":
                self.crop_x2 = max(x, self.crop_x1 + min_size)
                self.crop_y2 = max(y, self.crop_y1 + min_size)

        self._update_rect()

    def on_mouse_up(self, event):
        """Handle mouse button release"""
        self.dragging = None
        self.drag_start = None

    def apply_crop(self):
        """Apply the crop region and close"""
        # Convert to rotated image coordinates (what user sees)
        rot_x = int(self.crop_x1 / self.scale)
        rot_y = int(self.crop_y1 / self.scale)
        rot_w = int((self.crop_x2 - self.crop_x1) / self.scale)
        rot_h = int((self.crop_y2 - self.crop_y1) / self.scale)

        # Transform from rotated coordinates back to UNROTATED coordinates
        # because ffmpeg applies crop BEFORE rotation
        if self.rotation == "90 CW":
            # 90 CW: rotated (rx, ry, rw, rh) -> unrotated (ry, unrot_h - rx - rw, rh, rw)
            x = rot_y
            y = self.unrotated_h - rot_x - rot_w
            w = rot_h
            h = rot_w
        elif self.rotation == "90 CCW":
            # 90 CCW: rotated (rx, ry, rw, rh) -> unrotated (unrot_w - ry - rh, rx, rh, rw)
            x = self.unrotated_w - rot_y - rot_h
            y = rot_x
            w = rot_h
            h = rot_w
        elif self.rotation == "180":
            # 180: rotated (rx, ry, rw, rh) -> unrotated (unrot_w - rx - rw, unrot_h - ry - rh, rw, rh)
            x = self.unrotated_w - rot_x - rot_w
            y = self.unrotated_h - rot_y - rot_h
            w = rot_w
            h = rot_h
        else:
            # No rotation
            x = rot_x
            y = rot_y
            w = rot_w
            h = rot_h

        # Make sure dimensions are even (required for video encoding)
        w = w - (w % 2)
        h = h - (h % 2)

        # Display shows rotated dimensions (what user set), but stored coords are unrotated
        self.app.crop_region = (x, y, w, h)
        self.app.crop_status_var.set(f"{rot_w}x{rot_h} (unrot: {w}x{h} at {x},{y})")
        self.window.destroy()


class TimelapseGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Timelapse Creator")
        self.root.geometry("500x700")
        self.root.resizable(True, True)
        self.root.minsize(450, 670)

        # Platform runtime
        self.rt = RuntimeEnv()

        # Working directory
        self.work_dir = os.path.dirname(os.path.abspath(__file__))
        self.file_count = 0
        self.file_list = []  # Sorted list of image files
        self.file_type = None  # 'cr3' or 'jpg'
        self.img_width = 0
        self.img_height = 0
        self.preview_image_path = None

        # Crop settings (None = no crop, otherwise (x, y, w, h) in original image coords)
        self.crop_region = None

        # Hardware encoder detection (populated async after startup)
        self._hw_encoder = None

        # Auto-detect best input folder
        default_folder = self._find_best_input_folder()
        self._local_folder = default_folder

        # Notebook for tabs
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True)

        # Creator tab
        main = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(main, text="Creator")

        # Analyzer tab (populated in _build_analyzer_tab)
        self.analyzer_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.analyzer_frame, text="Analyzer")

        # Folder selection
        ttk.Label(main, text="Input Folder:").grid(row=0, column=0, sticky="w", pady=5)
        self.folder_var = tk.StringVar(value=default_folder)
        ttk.Entry(main, textvariable=self.folder_var, width=35).grid(row=0, column=1, pady=5)
        ttk.Button(main, text="Browse", command=self.browse_folder).grid(row=0, column=2, padx=5)

        # External source checkbox
        ext_frame = ttk.Frame(main)
        ext_frame.grid(row=1, column=0, columnspan=3, sticky="w", pady=2)
        self.external_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(ext_frame, text="Use external source:",
                        variable=self.external_var,
                        command=self._toggle_external_source).pack(side="left")
        self.external_path_var = tk.StringVar(value=self.rt.default_camera_path())
        self.external_path_entry = ttk.Entry(ext_frame, textvariable=self.external_path_var, width=25)
        self.external_path_entry.pack(side="left", padx=5)
        self.external_path_entry.configure(state="disabled")
        self.external_browse_btn = ttk.Button(ext_frame, text="Browse",
                                               command=self._browse_external, state="disabled")
        self.external_browse_btn.pack(side="left")
        self.external_path_entry.bind("<Return>", lambda e: self._apply_external_path())
        self.external_path_entry.bind("<FocusOut>", lambda e: self._apply_external_path())

        # File count and type display
        self.file_count_var = tk.StringVar(value="No files found")
        ttk.Label(main, textvariable=self.file_count_var, font=("", 9, "bold")).grid(row=2, column=0, columnspan=3, sticky="w", pady=5)

        # Frame range selection
        range_frame = ttk.LabelFrame(main, text="Frame Range", padding="5")
        range_frame.grid(row=3, column=0, columnspan=3, sticky="ew", pady=5)

        self.range_slider = RangeSlider(range_frame, from_=1, to=100,
                                         command=self.on_range_change, width=380)
        self.range_slider.pack(pady=(0, 5))

        range_info_frame = ttk.Frame(range_frame)
        range_info_frame.pack(fill='x')

        self.range_info_var = tk.StringVar(value="Using all frames")
        ttk.Label(range_info_frame, textvariable=self.range_info_var,
                  font=("", 8)).pack(side='left')

        ttk.Button(range_info_frame, text="Reset", command=self.reset_frame_range,
                   width=6).pack(side='right')

        # Mode selection
        ttk.Label(main, text="Mode:").grid(row=4, column=0, sticky="w", pady=10)
        self.mode_var = tk.StringVar(value="duration")
        mode_frame = ttk.Frame(main)
        mode_frame.grid(row=4, column=1, columnspan=2, sticky="w")
        ttk.Radiobutton(mode_frame, text="Set Duration", variable=self.mode_var,
                       value="duration", command=self.update_mode).pack(side="left")
        ttk.Radiobutton(mode_frame, text="Set Frame Rate", variable=self.mode_var,
                       value="fps", command=self.update_mode).pack(side="left", padx=10)

        # Duration input
        self.duration_frame = ttk.Frame(main)
        self.duration_frame.grid(row=5, column=0, columnspan=3, sticky="w", pady=5)
        ttk.Label(self.duration_frame, text="Duration (seconds):").pack(side="left")
        self.duration_var = tk.StringVar(value="60")
        self.duration_var.trace_add("write", lambda *args: self.update_calculations())
        self.duration_entry = ttk.Entry(self.duration_frame, textvariable=self.duration_var, width=10)
        self.duration_entry.pack(side="left", padx=5)
        ttk.Label(self.duration_frame, text="Max FPS:").pack(side="left", padx=(15, 0))
        self.max_fps_var = tk.StringVar(value="60")
        self.max_fps_var.trace_add("write", lambda *args: self.update_calculations())
        self.max_fps_entry = ttk.Entry(self.duration_frame, textvariable=self.max_fps_var, width=6)
        self.max_fps_entry.pack(side="left", padx=5)

        # FPS input
        self.fps_frame = ttk.Frame(main)
        self.fps_frame.grid(row=6, column=0, columnspan=3, sticky="w", pady=5)
        ttk.Label(self.fps_frame, text="Frame Rate (fps):").pack(side="left")
        self.fps_var = tk.StringVar(value="30")
        self.fps_var.trace_add("write", lambda *args: self.update_calculations())
        self.fps_entry = ttk.Entry(self.fps_frame, textvariable=self.fps_var, width=10)
        self.fps_entry.pack(side="left", padx=5)

        # Calculated values display
        calc_frame = ttk.LabelFrame(main, text="Output Preview", padding="10")
        calc_frame.grid(row=7, column=0, columnspan=3, sticky="ew", pady=10)

        self.calc_fps_var = tk.StringVar(value="-- fps")
        self.calc_duration_var = tk.StringVar(value="-- seconds")
        self.calc_images_var = tk.StringVar(value="--")

        ttk.Label(calc_frame, text="Frame Rate:").grid(row=0, column=0, sticky="w")
        ttk.Label(calc_frame, textvariable=self.calc_fps_var, font=("", 10, "bold")).grid(row=0, column=1, sticky="w", padx=10)

        ttk.Label(calc_frame, text="Duration:").grid(row=1, column=0, sticky="w")
        ttk.Label(calc_frame, textvariable=self.calc_duration_var, font=("", 10, "bold")).grid(row=1, column=1, sticky="w", padx=10)

        ttk.Label(calc_frame, text="Images:").grid(row=2, column=0, sticky="w")
        ttk.Label(calc_frame, textvariable=self.calc_images_var, font=("", 10, "bold")).grid(row=2, column=1, sticky="w", padx=10)

        # Resolution
        ttk.Label(main, text="Output Size:").grid(row=8, column=0, sticky="w", pady=5)
        res_frame = ttk.Frame(main)
        res_frame.grid(row=8, column=1, columnspan=2, sticky="w")

        self.resolution_var = tk.StringVar(value="1080p")
        res_combo = ttk.Combobox(res_frame, textvariable=self.resolution_var, width=12,
                                 values=["original", "4K", "2K", "1080p", "720p"])
        res_combo.pack(side="left")
        res_combo.bind("<<ComboboxSelected>>", self.on_resolution_change)

        self.detected_size_var = tk.StringVar(value="")
        ttk.Label(res_frame, textvariable=self.detected_size_var, font=("", 8)).pack(side="left", padx=10)

        # Rotation
        ttk.Label(main, text="Rotation:").grid(row=9, column=0, sticky="w", pady=5)
        self.rotation_var = tk.StringVar(value="none")
        rot_combo = ttk.Combobox(main, textvariable=self.rotation_var, width=20,
                                 values=["none", "90 CW", "90 CCW", "180"])
        rot_combo.grid(row=9, column=1, sticky="w")

        # Crop
        ttk.Label(main, text="Crop:").grid(row=10, column=0, sticky="w", pady=5)
        crop_frame = ttk.Frame(main)
        crop_frame.grid(row=10, column=1, columnspan=2, sticky="w")
        ttk.Button(crop_frame, text="Set Crop...", command=self.open_crop_window).pack(side="left")
        self.crop_status_var = tk.StringVar(value="No crop")
        ttk.Label(crop_frame, textvariable=self.crop_status_var, font=("", 8)).pack(side="left", padx=10)
        ttk.Button(crop_frame, text="Clear", command=self.clear_crop).pack(side="left")

        # Deflicker
        self.deflicker_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(main, text="Apply deflicker (reduces exposure flicker)",
                       variable=self.deflicker_var).grid(row=11, column=0, columnspan=3, sticky="w", pady=5)

        # Encoding speed
        ttk.Label(main, text="Encoding:").grid(row=12, column=0, sticky="w", pady=5)
        enc_frame = ttk.Frame(main)
        enc_frame.grid(row=12, column=1, columnspan=2, sticky="w")
        self.speed_var = tk.StringVar(value="fast")
        speed_combo = ttk.Combobox(enc_frame, textvariable=self.speed_var, width=10,
                                   values=["fast", "balanced", "quality"], state="readonly")
        speed_combo.pack(side="left")
        self._hw_label_var = tk.StringVar(value="detecting...")
        ttk.Label(enc_frame, textvariable=self._hw_label_var, font=("", 8)).pack(side="left", padx=8)

        # Progress
        self.progress_var = tk.StringVar(value="Ready")
        ttk.Label(main, textvariable=self.progress_var, font=("", 9)).grid(row=13, column=0, columnspan=3, pady=5)

        self.progress_bar = ttk.Progressbar(main, mode='determinate', length=400, maximum=100)
        self.progress_bar.grid(row=14, column=0, columnspan=3, pady=5)
        self.progress_bar['value'] = 0

        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=15, column=0, columnspan=3, pady=20)

        start_btn = ttk.Button(btn_frame, text="  START  ", command=self.create_timelapse)
        start_btn.pack(side="left", padx=10, ipadx=20, ipady=5)

        dryrun_btn = ttk.Button(btn_frame, text="Dry Run (30)", command=self.create_dry_run)
        dryrun_btn.pack(side="left", padx=5)

        ttk.Button(btn_frame, text="Convert RAWs", command=self.convert_raws).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Open Folder", command=self.open_folder).pack(side="left", padx=5)

        self.update_mode()
        self.count_files()

        # Build the analyzer tab
        self._build_analyzer_tab()

        # Detect hardware encoder in background
        threading.Thread(target=self._detect_hw_encoder, daemon=True).start()

    def _detect_hw_encoder(self):
        """Probe ffmpeg for available hardware encoders. Updates UI label when done."""
        try:
            result = self.rt.run(
                "ffmpeg -hide_banner -encoders 2>/dev/null",
                capture_output=True, text=True, timeout=15
            )
            output = result.stdout + result.stderr
            if "h264_nvenc" in output:
                self._hw_encoder = "nvenc"
                label = "GPU: NVENC"
            elif "h264_amf" in output:
                self._hw_encoder = "amf"
                label = "GPU: AMF"
            elif "h264_qsv" in output:
                self._hw_encoder = "qsv"
                label = "GPU: QSV"
            else:
                self._hw_encoder = None
                label = "CPU only"
        except Exception:
            self._hw_encoder = None
            label = "CPU only"
        self.root.after(0, lambda: self._hw_label_var.set(label))

    def _build_encoder_args(self):
        """Return ffmpeg encoder/quality arguments based on speed setting and detected hardware."""
        speed = self.speed_var.get()
        hw = self._hw_encoder

        if hw == "nvenc" and speed in ("fast", "balanced"):
            # p1=fastest, p7=slowest. p2 and p4 are good tradeoffs.
            preset = "p2" if speed == "fast" else "p4"
            return f"-c:v h264_nvenc -preset {preset} -cq 18 -pix_fmt yuv420p"
        elif hw == "amf" and speed in ("fast", "balanced"):
            quality = "speed" if speed == "fast" else "balanced"
            return f"-c:v h264_amf -quality {quality} -qp_i 18 -qp_p 18 -pix_fmt yuv420p"
        elif hw == "qsv" and speed in ("fast", "balanced"):
            preset = "veryfast" if speed == "fast" else "fast"
            return f"-c:v h264_qsv -preset {preset} -global_quality 18 -pix_fmt yuv420p"
        else:
            # Software fallback: fast=veryfast, balanced=fast, quality=medium
            sw_presets = {"fast": "veryfast", "balanced": "fast", "quality": "medium"}
            preset = sw_presets.get(speed, "fast")
            return f"-c:v libx264 -preset {preset} -crf 18 -pix_fmt yuv420p"

    def _parallel_encode(self, selected_files, fps, vf, output_wsl,
                          log_lines, mode_text, p_start, p_end,
                          wsl_paths=False):
        """
        Encode frames in parallel: split into N segments, run N ffmpeg instances,
        copy-join the results. No deflicker in this pass (handled by caller).
        selected_files: Windows paths unless wsl_paths=True.
        Returns True on success.
        """
        import time as _time
        n_cpu = os.cpu_count() or 8
        n_segs = min(12, max(4, n_cpu // 2))
        n_segs = min(n_segs, len(selected_files))
        chunk = len(selected_files) // n_segs
        frame_dur = 1.0 / fps

        tmp = self.rt.tmp
        seg_concat_wins = []
        seg_out_paths = []

        for i in range(n_segs):
            s = i * chunk
            e = (i + 1) * chunk if i < n_segs - 1 else len(selected_files)
            concat_win = os.path.join(self.work_dir, f"temp_seg{i}.txt")
            with open(concat_win, 'w', newline='\n') as f:
                for p in selected_files[s:e]:
                    wp = p if wsl_paths else self.rt.to_path(p)
                    wp = wp.replace("'", "'\\''")
                    f.write(f"file '{wp}'\n")
                    f.write(f"duration {frame_dur:.6f}\n")
            seg_concat_wins.append(concat_win)
            seg_out_paths.append(f"{tmp}/tl_seg{i}.mp4")

        # Clear any stale segment files
        self.rt.run(f"rm -f {tmp}/tl_seg*.mp4", capture_output=True)

        vf_arg = f'-vf "{vf}"' if vf else ""
        procs = []
        for i in range(n_segs):
            cmd = (
                f'ffmpeg -threads 2 -f concat -safe 0 -i "{self.rt.to_path(seg_concat_wins[i])}" '
                f'-r {fps:.4f} -c:v libx264 -preset ultrafast -crf 18 -pix_fmt yuv420p '
                f'-force_key_frames 00:00:00 {vf_arg} -y "{seg_out_paths[i]}" 2>/dev/null'
            )
            proc = self.rt.popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(proc)
            log_lines.append(f"[SEG {i}] {cmd}")

        # Poll progress while waiting
        while any(p.poll() is None for p in procs):
            done = sum(1 for p in procs if p.poll() is not None)
            pct = p_start + int(done / n_segs * (p_end - p_start - 8))
            self.root.after(0, lambda p=pct, d=done, n=n_segs, mt=mode_text:
                            self.set_progress(p, f"{mt}Encoding ({d}/{n} segments done)..."))
            _time.sleep(0.5)

        # Verify all segments produced output
        produced = sum(1 for p in seg_out_paths if self._shell_file_exists(p))
        if produced < n_segs:
            log_lines.append(f"[SEG ERROR] Only {produced} of {n_segs} segments produced")
            return False

        # Copy-join all segments
        join_list_win = os.path.join(self.work_dir, "temp_join_list.txt")
        with open(join_list_win, 'w', newline='\n') as f:
            for p in seg_out_paths:
                f.write(f"file '{p}'\n")

        self.root.after(0, lambda mt=mode_text, pe=p_end-4:
                        self.set_progress(pe, f"{mt}Joining segments..."))

        join_cmd = f'ffmpeg -f concat -safe 0 -i "{self.rt.to_path(join_list_win)}" -c:v copy -y "{output_wsl}" 2>/dev/null'
        result = self.rt.run(join_cmd, capture_output=True, text=True)
        log_lines.append(f"[JOIN] {join_cmd}")
        log_lines.append(f"[JOIN STDERR] {result.stderr}")

        # Cleanup temp files
        for p in seg_concat_wins:
            try: os.remove(p)
            except: pass
        try: os.remove(join_list_win)
        except: pass
        self.rt.run(f"rm -f {tmp}/tl_seg*.mp4", capture_output=True)

        return result.returncode == 0

    def _shell_file_exists(self, shell_path):
        """Check whether a file at a shell path exists (handles WSL /tmp paths)."""
        if self.rt.mode == 'wsl' and shell_path.startswith('/'):
            r = self.rt.run(f'[ -f "{shell_path}" ]', capture_output=True)
            return r.returncode == 0
        return os.path.isfile(shell_path)

    def _find_best_input_folder(self):
        """Auto-detect the best input folder based on available files"""
        folders_to_check = [
            os.path.join(self.work_dir, "raw"),
            os.path.join(self.work_dir, "converted"),
            self.work_dir
        ]

        for folder in folders_to_check:
            if os.path.isdir(folder):
                cr3_files = glob.glob(os.path.join(folder, "*.CR3")) + glob.glob(os.path.join(folder, "*.cr3"))
                jpg_files = glob.glob(os.path.join(folder, "*.jpg")) + glob.glob(os.path.join(folder, "*.JPG"))

                if len(set(cr3_files)) > 0 or len(set(jpg_files)) > 0:
                    return folder

        return os.path.join(self.work_dir, "raw")

    def _to_wsl_path(self, path):
        """Convert a path for use in shell commands (delegates to RuntimeEnv)."""
        return self.rt.to_path(path)

    def _ensure_wsl_drive(self, shell_path):
        """Mount a Windows drive in WSL if not already accessible. No-op on non-WSL."""
        if self.rt.mode != 'wsl':
            return True
        parts = shell_path.split('/')
        if len(parts) >= 3 and parts[1] == 'mnt' and len(parts[2]) == 1:
            drive_letter = parts[2]
            if drive_letter == 'c':
                return True
            mount_point = f"/mnt/{drive_letter}"
            drive = f"{drive_letter.upper()}:"
            check = subprocess.run(["wsl", "bash", "-c", f'[ -d "{shell_path}" ]'],
                                   capture_output=True, timeout=10)
            if check.returncode == 0:
                return True
            mount_cmd = f'mkdir -p "{mount_point}" && mount -t drvfs "{drive}" "{mount_point}"'
            subprocess.run(["wsl", "-u", "root", "bash", "-c", mount_cmd],
                           capture_output=True, timeout=15)
            verify = subprocess.run(["wsl", "bash", "-c", f'[ -d "{shell_path}" ]'],
                                    capture_output=True, timeout=10)
            return verify.returncode == 0
        return True

    def _toggle_external_source(self):
        """Toggle between local and external source folders"""
        if self.external_var.get():
            self._local_folder = self.folder_var.get()
            self.external_path_entry.configure(state="normal")
            self.external_browse_btn.configure(state="normal")
            ext_path = self.external_path_var.get()
            self.folder_var.set(ext_path)
            self.count_files()
        else:
            self.external_path_entry.configure(state="disabled")
            self.external_browse_btn.configure(state="disabled")
            self.folder_var.set(self._local_folder)
            self.count_files()

    def _browse_external(self):
        """Browse for external source folder"""
        initial = self.external_path_var.get()
        if not os.path.isdir(initial):
            initial = self.work_dir
        folder = filedialog.askdirectory(initialdir=initial)
        if folder:
            self.external_path_var.set(folder)
            self.folder_var.set(folder)
            self.count_files()

    def _apply_external_path(self):
        """Apply the external path entry when user presses Enter or leaves field"""
        if self.external_var.get():
            self.folder_var.set(self.external_path_var.get())
            self.count_files()

    def count_files(self):
        """Count image files in the selected folder and detect type"""
        folder = self.folder_var.get()
        # Ensure external drives (D:, E:, etc.) are mounted in WSL
        self._ensure_wsl_drive(self._to_wsl_path(folder))
        self.img_width = 0
        self.img_height = 0
        self.preview_image_path = None
        self.crop_region = None  # Reset crop when folder changes
        self.file_list = []

        if os.path.isdir(folder):
            cr3_files = sorted(set(glob.glob(os.path.join(folder, "*.CR3")) + glob.glob(os.path.join(folder, "*.cr3"))), key=os.path.getmtime)
            jpg_files = sorted(set(glob.glob(os.path.join(folder, "*.jpg")) + glob.glob(os.path.join(folder, "*.JPG")) + glob.glob(os.path.join(folder, "*.jpeg"))), key=os.path.getmtime)

            if len(cr3_files) > 0:
                self.file_list = cr3_files
                self.file_count = len(cr3_files)
                self.file_type = "cr3"
                self.file_count_var.set(f"Found {self.file_count} CR3 (RAW) files")
                self.detected_size_var.set("")
                # Use middle image for preview
                self.preview_image_path = cr3_files[len(cr3_files) // 2]
                # Try to detect dimensions from embedded JPEG preview
                self._detect_cr3_size(self.preview_image_path)
            elif len(jpg_files) > 0:
                self.file_list = jpg_files
                self.file_count = len(jpg_files)
                self.file_type = "jpg"
                self.file_count_var.set(f"Found {self.file_count} JPEG files")
                # Use middle image for preview
                mid_idx = len(jpg_files) // 2
                self.preview_image_path = jpg_files[mid_idx]
                # Detect dimensions from middle image
                self._detect_image_size(jpg_files[mid_idx])
            else:
                self.file_count = 0
                self.file_type = None
                self.file_count_var.set("No CR3 or JPEG files found")
                self.detected_size_var.set("")
        else:
            self.file_count = 0
            self.file_type = None
            self.file_count_var.set("Folder not found")
            self.detected_size_var.set("")

        # Update range slider
        if self.file_count > 0:
            self.range_slider.set_range(1, self.file_count)
        else:
            self.range_slider.set_range(1, 100)
        self.update_range_info()
        self.update_calculations()

    def _detect_image_size(self, image_path):
        """Detect image dimensions using PIL (no WSL subprocess needed)"""
        try:
            img = Image.open(image_path)
            self.img_width, self.img_height = img.size
            img.close()
            orientation = "portrait" if self.img_height > self.img_width else "landscape"
            self.detected_size_var.set(f"({self.img_width}x{self.img_height} {orientation})")
        except Exception:
            self.detected_size_var.set("")

    def _detect_cr3_size(self, cr3_path):
        """Detect image dimensions from a CR3 file using exiftool"""
        try:
            cmd = f'exiftool -s -s -s -ImageWidth -ImageHeight "{self.rt.to_path(cr3_path)}"'
            result = self.rt.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if len(lines) >= 2:
                    self.img_width = int(lines[0].strip())
                    self.img_height = int(lines[1].strip())
                    orientation = "portrait" if self.img_height > self.img_width else "landscape"
                    self.detected_size_var.set(f"({self.img_width}x{self.img_height} {orientation})")
        except Exception:
            self.detected_size_var.set("")

    def on_resolution_change(self, event=None):
        """Handle resolution dropdown change"""
        pass  # Could add custom size input here later

    def clear_crop(self):
        """Clear the current crop region"""
        self.crop_region = None
        self.crop_status_var.set("No crop")

    def on_range_change(self, low, high):
        """Handle range slider changes"""
        self.update_range_info()
        self.update_calculations()

    def reset_frame_range(self):
        """Reset frame range to use all frames"""
        if self.file_count > 0:
            self.range_slider.set(1, self.file_count)
        self.update_range_info()
        self.update_calculations()

    def update_range_info(self):
        """Update the range info label"""
        low, high = self.range_slider.get()
        selected = high - low + 1
        if self.file_count > 0 and selected == self.file_count:
            self.range_info_var.set("Using all frames")
        else:
            self.range_info_var.set(f"Using {selected} frames (#{low} to #{high})")

    def get_selected_frame_count(self):
        """Get the number of frames in the selected range"""
        low, high = self.range_slider.get()
        return high - low + 1

    def _extract_cr3_preview(self):
        """Extract a single JPEG preview from the middle CR3 file for crop preview"""
        cr3_path = self.preview_image_path
        preview_dir = os.path.join(self.work_dir, "preview_temp")
        os.makedirs(preview_dir, exist_ok=True)

        preview_jpg = os.path.join(preview_dir, "crop_preview.jpg")

        wsl_out = f"{self.rt.to_path(preview_dir)}/crop_preview.jpg"
        cmd = f'exiftool -b -JpgFromRaw "{self.rt.to_path(cr3_path)}" > "{wsl_out}"'
        result = self.rt.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode == 0 and os.path.exists(preview_jpg) and os.path.getsize(preview_jpg) > 0:
            return preview_jpg
        return None

    def open_crop_window(self):
        """Open a window to set crop region visually"""
        if not self.preview_image_path:
            messagebox.showerror("Error", "No images found to preview")
            return

        # For CR3 files, extract a single frame preview first
        if self.file_type == "cr3":
            self.set_progress(10, "Extracting preview from RAW file...")
            preview_path = self._extract_cr3_preview()
            if not preview_path:
                messagebox.showerror("Error", "Failed to extract preview from CR3 file.\nCheck that exiftool is installed.")
                self.set_progress(0, "")
                return
            # Temporarily swap preview path so CropWindow uses the extracted JPEG
            original_preview = self.preview_image_path
            self.preview_image_path = preview_path
            # Detect dimensions from the extracted preview if not already known
            if self.img_width == 0 or self.img_height == 0:
                self._detect_image_size(preview_path)
            self.set_progress(0, "")
            CropWindow(self.root, self)
            # Restore original CR3 path
            self.preview_image_path = original_preview
        else:
            CropWindow(self.root, self)

    def update_calculations(self):
        """Update the calculated FPS and duration based on current settings"""
        selected_count = self.get_selected_frame_count()

        if self.file_count == 0 or selected_count == 0:
            self.calc_fps_var.set("-- fps")
            self.calc_duration_var.set("-- seconds")
            self.calc_images_var.set("--")
            return

        try:
            if self.mode_var.get() == "duration":
                duration = float(self.duration_var.get()) if self.duration_var.get() else 0
                max_fps = float(self.max_fps_var.get()) if self.max_fps_var.get() else 60

                if duration > 0:
                    raw_fps = selected_count / duration

                    # Check if we need to skip frames
                    if raw_fps > max_fps:
                        # Calculate skip factor and actual images used
                        skip = int(raw_fps / max_fps)
                        if skip < 1:
                            skip = 1
                        images_used = selected_count // skip
                        actual_fps = images_used / duration
                        self.calc_fps_var.set(f"{actual_fps:.2f} fps (capped from {raw_fps:.0f})")
                        self.calc_images_var.set(f"{images_used} of {selected_count} (skip every {skip})")
                    else:
                        self.calc_fps_var.set(f"{raw_fps:.2f} fps")
                        self.calc_images_var.set(f"{selected_count} (selected)")

                    if duration >= 60:
                        mins = int(duration // 60)
                        secs = duration % 60
                        self.calc_duration_var.set(f"{mins}m {secs:.0f}s ({duration:.1f}s)")
                    else:
                        self.calc_duration_var.set(f"{duration:.1f} seconds")
                else:
                    self.calc_fps_var.set("-- fps")
                    self.calc_duration_var.set("-- seconds")
                    self.calc_images_var.set("--")
            else:
                fps = float(self.fps_var.get()) if self.fps_var.get() else 0
                if fps > 0:
                    duration = selected_count / fps
                    self.calc_fps_var.set(f"{fps:.2f} fps")
                    self.calc_images_var.set(f"{selected_count} (selected)")

                    if duration >= 60:
                        mins = int(duration // 60)
                        secs = duration % 60
                        self.calc_duration_var.set(f"{mins}m {secs:.0f}s ({duration:.1f}s)")
                    else:
                        self.calc_duration_var.set(f"{duration:.1f} seconds")
                else:
                    self.calc_fps_var.set("-- fps")
                    self.calc_duration_var.set("-- seconds")
                    self.calc_images_var.set("--")
        except ValueError:
            self.calc_fps_var.set("-- fps")
            self.calc_duration_var.set("-- seconds")
            self.calc_images_var.set("--")

    def browse_folder(self):
        folder = filedialog.askdirectory(initialdir=self.work_dir)
        if folder:
            self.folder_var.set(folder)
            self.count_files()

    def update_mode(self):
        if self.mode_var.get() == "duration":
            self.duration_entry.configure(state="normal")
            self.fps_entry.configure(state="disabled")
        else:
            self.fps_entry.configure(state="normal")
            self.duration_entry.configure(state="disabled")
        self.update_calculations()

    def open_folder(self):
        self.rt.open_folder(self.work_dir)

    def create_timelapse(self):
        if self.file_count == 0:
            messagebox.showerror("Error", "No image files found in the selected folder")
            return
        threading.Thread(target=self._run_timelapse, args=(None,), daemon=True).start()

    def create_dry_run(self):
        if self.file_count == 0:
            messagebox.showerror("Error", "No image files found in the selected folder")
            return
        threading.Thread(target=self._run_timelapse, args=(30,), daemon=True).start()

    def convert_raws(self):
        """Convert CR3 RAW files to JPEGs for preview/cropping"""
        if self.file_type != "cr3":
            messagebox.showinfo("Info", "No CR3 files found. This button extracts JPEGs from RAW files.")
            return
        threading.Thread(target=self._run_convert_raws, daemon=True).start()

    def _run_convert_raws(self):
        """Extract embedded JPEGs from CR3 files"""
        input_folder = self.folder_var.get()
        converted_folder = os.path.join(self.work_dir, "converted")

        wsl_input = self.rt.to_path(input_folder)
        wsl_work = self.rt.to_path(self.work_dir)
        self._ensure_wsl_drive(wsl_input)

        try:
            self.root.after(0, lambda: self.set_progress(10, f"Preparing to convert {self.file_count} RAW files..."))

            # Create/clear converted folder
            prep_cmd = f'cd "{wsl_work}" && rm -rf converted && mkdir -p converted'
            self.rt.run(prep_cmd, capture_output=True, text=True)

            self.root.after(0, lambda: self.set_progress(20, f"Extracting JPEGs from {self.file_count} RAW files..."))

            # Extract JPEGs
            extract_cmd = f'exiftool -b -JpgFromRaw -w "{wsl_work}/converted/%f.jpg" -ext cr3 "{wsl_input}/"'
            result = self.rt.run(extract_cmd, capture_output=True, text=True)

            self.root.after(0, lambda: self.set_progress(90, "Conversion complete"))

            # Count converted files
            jpg_count = len(glob.glob(os.path.join(converted_folder, "*.jpg")))

            if jpg_count > 0:
                # Switch to converted folder
                self.root.after(0, lambda: self.folder_var.set(converted_folder))
                self.root.after(0, lambda: self.count_files())
                self.root.after(0, lambda: self.set_progress(100, f"Converted {jpg_count} files. Now select crop area."))
                self.root.after(100, lambda: messagebox.showinfo("Success",
                    f"Extracted {jpg_count} JPEGs to 'converted' folder.\n\n"
                    "Input folder has been switched. You can now set the crop area."))
            else:
                self.root.after(0, lambda: self.set_progress(0, "Conversion failed"))
                self.root.after(100, lambda: messagebox.showerror("Error",
                    f"No JPEGs extracted. Check that exiftool is installed (brew/apt/choco).\n\nStderr: {result.stderr[:500]}"))

        except Exception as e:
            self.root.after(0, lambda: self.set_progress(0, f"Error: {str(e)}"))
            self.root.after(100, lambda: messagebox.showerror("Error", f"Conversion failed: {str(e)}"))

    def set_progress(self, value, text):
        """Update progress bar and text from any thread"""
        self.progress_bar['value'] = value
        self.progress_var.set(text)
        self.root.update_idletasks()

    def _run_timelapse(self, limit=None):
        input_folder = self.folder_var.get()

        # Get frame range selection
        range_start, range_end = self.range_slider.get()
        selected_count = range_end - range_start + 1

        # Determine actual file count (limited for dry run)
        actual_count = min(selected_count, limit) if limit else selected_count
        is_dry_run = limit is not None

        # Generate timestamped output filename
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        suffix = "_dryrun" if is_dry_run else ""
        output_filename = f"timelapse_{timestamp}{suffix}.mp4"
        self.output_file = os.path.join(self.work_dir, output_filename)
        log_filename = f"timelapse_{timestamp}_error.log"
        log_file = os.path.join(self.work_dir, log_filename)

        # Collect log output
        log_lines = []
        log_lines.append(f"Timelapse Creation Log - {timestamp}")
        log_lines.append(f"Input folder: {input_folder}")
        log_lines.append(f"File type: {self.file_type}")
        log_lines.append(f"Total files: {self.file_count}")
        log_lines.append(f"Frame range: {range_start} to {range_end} ({selected_count} frames)")
        log_lines.append(f"Actual count: {actual_count}" + (f" (dry run limited)" if is_dry_run else ""))
        log_lines.append(f"Resolution: {self.resolution_var.get()}")
        log_lines.append(f"Rotation: {self.rotation_var.get()}")
        log_lines.append(f"Crop: {self.crop_region if self.crop_region else 'None'}")
        log_lines.append(f"Deflicker: {self.deflicker_var.get()}")
        log_lines.append(f"Max FPS: {self.max_fps_var.get() if self.mode_var.get() == 'duration' else 'N/A'}")
        log_lines.append("")

        wsl_input = self.rt.to_path(input_folder)
        wsl_work = self.rt.to_path(self.work_dir)
        self._ensure_wsl_drive(wsl_input)

        # Build ffmpeg filter based on settings
        res_choice = self.resolution_var.get()
        vf_parts = []

        # Crop (apply first, before rotation/scaling)
        if self.crop_region:
            x, y, w, h = self.crop_region
            vf_parts.append(f"crop={w}:{h}:{x}:{y}")

        # Rotation (apply after crop, before scaling)
        rot_choice = self.rotation_var.get()
        if rot_choice == "90 CW":
            vf_parts.append("transpose=1")
        elif rot_choice == "90 CCW":
            vf_parts.append("transpose=2")
        elif rot_choice == "180":
            vf_parts.append("transpose=1,transpose=1")

        if res_choice == "original":
            # No scaling, keep original size
            pass
        elif res_choice == "4K":
            # Scale so longest side is 3840
            vf_parts.append("scale='if(gt(iw,ih),3840,-2)':'if(gt(iw,ih),-2,3840)'")
        elif res_choice == "2K":
            # Scale so longest side is 2560
            vf_parts.append("scale='if(gt(iw,ih),2560,-2)':'if(gt(iw,ih),-2,2560)'")
        elif res_choice == "1080p":
            # Scale so longest side is 1920, maintain aspect ratio
            vf_parts.append("scale='if(gt(iw,ih),1920,-2)':'if(gt(iw,ih),-2,1920)'")
        elif res_choice == "720p":
            # Scale so longest side is 1280
            vf_parts.append("scale='if(gt(iw,ih),1280,-2)':'if(gt(iw,ih),-2,1280)'")

        if self.deflicker_var.get():
            vf_parts.append("deflicker=mode=pm:size=5")

        vf = ",".join(vf_parts) if vf_parts else "null"

        # Get fps value and skip factor
        skip_factor = 1
        if is_dry_run:
            fps = 30.0
        elif self.mode_var.get() == "duration":
            duration = float(self.duration_var.get())
            max_fps = float(self.max_fps_var.get()) if self.max_fps_var.get() else 60
            raw_fps = selected_count / duration
            if raw_fps > max_fps:
                skip_factor = int(raw_fps / max_fps)
                if skip_factor < 1:
                    skip_factor = 1
                images_used = selected_count // skip_factor
                fps = images_used / duration
            else:
                fps = raw_fps
        else:
            fps = float(self.fps_var.get())

        def write_log(log_lines, log_file):
            """Write log file on failure"""
            with open(log_file, 'w') as f:
                f.write('\n'.join(log_lines))

        try:
            mode_text = "DRY RUN: " if is_dry_run else ""

            if self.file_type == "cr3":
                # Step 1: Prepare (10%)
                self.root.after(0, lambda mt=mode_text: self.set_progress(10, f"{mt}Step 1/3: Preparing..."))

                tmp = self.rt.tmp
                prep_cmd = f'rm -rf {tmp}/tl_converted && mkdir -p {tmp}/tl_converted'
                log_lines.append(f"[PREP] {prep_cmd}")
                result = self.rt.run(prep_cmd, capture_output=True, text=True)
                log_lines.append(f"[PREP STDOUT] {result.stdout}")
                log_lines.append(f"[PREP STDERR] {result.stderr}")
                log_lines.append("")

                # Step 2: Batch extract selected CR3s (single exiftool invocation)
                frame_start = range_start - 1  # Convert to 0-indexed
                frame_end = range_end
                selected_files = self.file_list[frame_start:frame_end]
                if skip_factor > 1:
                    selected_files = selected_files[::skip_factor]
                if is_dry_run:
                    selected_files = selected_files[:actual_count]

                self.root.after(0, lambda ac=len(selected_files), mt=mode_text: self.set_progress(20, f"{mt}Step 2/3: Extracting {ac} JPEGs from RAW (batch)..."))

                # Write file list for parallel extraction (one shell path per line)
                filelist_path = os.path.join(self.work_dir, "temp_cr3_list.txt")
                with open(filelist_path, 'w', newline='\n') as f:
                    for cr3_path in selected_files:
                        f.write(self.rt.to_path(cr3_path) + '\n')

                wsl_filelist = self.rt.to_path(filelist_path)
                # Use xargs -P for parallel extraction (4 workers); fall back to serial if xargs unavailable
                extract_cmd = (
                    f'cat "{wsl_filelist}" | xargs -P 4 -I{{}} '
                    f'exiftool -b -JpgFromRaw -w "{tmp}/tl_converted/%f.jpg" "{{}}" '
                    f'|| exiftool -b -JpgFromRaw -w "{tmp}/tl_converted/%f.jpg" -@ "{wsl_filelist}"'
                )
                log_lines.append(f"[EXTRACT] Parallel extracting {len(selected_files)} CR3 files")
                log_lines.append(f"[EXTRACT CMD] {extract_cmd}")
                result = self.rt.run(extract_cmd, capture_output=True, text=True)
                log_lines.append(f"[EXTRACT STDOUT] {result.stdout}")
                log_lines.append(f"[EXTRACT STDERR] {result.stderr}")
                log_lines.append("")

                # Clean up file list
                try:
                    os.remove(filelist_path)
                except:
                    pass

                self.root.after(0, lambda mt=mode_text: self.set_progress(60, f"{mt}Step 2/3: JPEGs extracted"))

                # Step 3: Encode video
                self.root.after(0, lambda mt=mode_text: self.set_progress(70, f"{mt}Step 3/3: Encoding video (parallel)..."))

                tmp = self.rt.tmp
                # Build list of extracted JPEG paths in tmp/tl_converted
                extracted_wsl = [
                    f"{tmp}/tl_converted/{os.path.splitext(os.path.basename(p))[0]}.jpg"
                    for p in selected_files
                ]

                vf_no_dfl_parts = [p for p in vf_parts if 'deflicker' not in p]
                vf_no_dfl = ",".join(vf_no_dfl_parts) if vf_no_dfl_parts else ""
                wsl_output = f"{wsl_work}/{output_filename}"

                if self.deflicker_var.get():
                    wsl_temp = f"{tmp}/tl_joined_temp.mp4"
                    ok = self._parallel_encode(extracted_wsl, fps, vf_no_dfl,
                                               wsl_temp, log_lines, mode_text, 70, 85,
                                               wsl_paths=True)
                    if ok:
                        self.root.after(0, lambda mt=mode_text: self.set_progress(88, f"{mt}Applying deflicker..."))
                        enc_args = self._build_encoder_args()
                        dfl_cmd = (
                            f'cd "{wsl_work}" && ffmpeg -threads 0 -i "{wsl_temp}" '
                            f'{enc_args} -vf "deflicker=mode=am:size=3" -y "{output_filename}" 2>/dev/null'
                        )
                        self.rt.run(dfl_cmd, capture_output=True)
                        self.rt.run(f"rm -f {wsl_temp}", capture_output=True)
                else:
                    self._parallel_encode(extracted_wsl, fps, vf_no_dfl,
                                          wsl_output, log_lines, mode_text, 70, 90,
                                          wsl_paths=True)

                # Cleanup temp dir
                self.rt.run(f"rm -rf {tmp}/tl_converted", capture_output=True)

                self.root.after(0, lambda mt=mode_text: self.set_progress(90, f"{mt}Encoding complete"))

            else:
                # JPEG path: parallel segment encode for speed
                tmp = self.rt.tmp
                frame_start = range_start - 1
                frame_end = range_end
                selected_files = self.file_list[frame_start:frame_end]
                if skip_factor > 1:
                    selected_files = selected_files[::skip_factor]
                if is_dry_run:
                    selected_files = selected_files[:actual_count]

                n_segs = min(12, max(4, os.cpu_count() or 8))
                n_segs = min(n_segs, len(selected_files))
                log_lines.append(f"[PARALLEL] {len(selected_files)} files, {n_segs} segments")
                self.root.after(0, lambda ac=len(selected_files), ns=n_segs, mt=mode_text:
                                self.set_progress(10, f"{mt}Encoding {ac} frames ({ns} parallel jobs)..."))

                # Build vf chain without deflicker (deflicker runs as a post-pass on small frames)
                vf_no_dfl_parts = [p for p in vf_parts if 'deflicker' not in p]
                vf_no_dfl = ",".join(vf_no_dfl_parts) if vf_no_dfl_parts else ""

                wsl_output = f"{wsl_work}/{output_filename}"

                if self.deflicker_var.get():
                    # Encode to temp file, then deflicker pass
                    wsl_temp = f"{tmp}/tl_joined_temp.mp4"
                    ok = self._parallel_encode(selected_files, fps, vf_no_dfl,
                                               wsl_temp, log_lines, mode_text, 10, 75)
                    if ok:
                        self.root.after(0, lambda mt=mode_text: self.set_progress(80, f"{mt}Applying deflicker..."))
                        enc_args = self._build_encoder_args()
                        dfl_cmd = (
                            f'cd "{wsl_work}" && ffmpeg -threads 0 -i "{wsl_temp}" '
                            f'{enc_args} -vf "deflicker=mode=am:size=3" -y "{output_filename}" 2>/dev/null'
                        )
                        result = self.rt.run(dfl_cmd, capture_output=True, text=True)
                        log_lines.append(f"[DEFLICKER] {dfl_cmd}")
                        log_lines.append(f"[DEFLICKER STDERR] {result.stderr}")
                        self.rt.run(f"rm -f {wsl_temp}", capture_output=True)
                else:
                    ok = self._parallel_encode(selected_files, fps, vf_no_dfl,
                                               wsl_output, log_lines, mode_text, 10, 90)

                self.root.after(0, lambda mt=mode_text: self.set_progress(90, f"{mt}Encoding complete"))

            # Final: Complete
            if os.path.exists(self.output_file):
                self.root.after(0, lambda: self.set_progress(100, f"Complete! {output_filename}"))
                self.root.after(100, lambda: messagebox.showinfo("Success", f"Timelapse created:\n{output_filename}"))
            else:
                log_lines.append("[ERROR] Output file not created")
                write_log(log_lines, log_file)
                self.root.after(0, lambda: self.set_progress(0, f"Error: See {log_filename}"))
                self.root.after(100, lambda: messagebox.showerror("Error", f"Failed to create timelapse.\nLog saved to:\n{log_filename}"))

        except Exception as e:
            log_lines.append(f"[EXCEPTION] {str(e)}")
            write_log(log_lines, log_file)
            self.root.after(0, lambda: self.set_progress(0, f"Error: See {log_filename}"))
            self.root.after(100, lambda: messagebox.showerror("Error", f"Error: {str(e)}\n\nLog saved to:\n{log_filename}"))

    # ---- Motion Analyzer Tab ----

    def _build_analyzer_tab(self):
        """Build the Motion Analyzer tab UI"""
        frame = self.analyzer_frame

        # Analyzer state
        self._analysis_running = False
        self._analysis_cancel = False
        self._heatmap_base = None      # RGBA base image (middle frame)
        self._heatmap_raw = None       # Grayscale heatmap accumulator
        self._heatmap_photo = None     # Keep reference for display
        self._render_after_id = None   # Debounce timer

        # Source selection
        src_frame = ttk.LabelFrame(frame, text="Source", padding="5")
        src_frame.pack(fill="x", pady=(0, 5))

        self._analyzer_source = tk.StringVar(value="sequence")
        ttk.Radiobutton(src_frame, text="Image Sequence", variable=self._analyzer_source,
                        value="sequence", command=self._on_source_change).pack(side="left")
        ttk.Radiobutton(src_frame, text="Video File", variable=self._analyzer_source,
                        value="video", command=self._on_source_change).pack(side="left", padx=(10, 0))

        vid_frame = ttk.Frame(src_frame)
        vid_frame.pack(fill="x", pady=(5, 0))
        self._video_path_var = tk.StringVar()
        self._video_entry = ttk.Entry(vid_frame, textvariable=self._video_path_var, width=35)
        self._video_entry.pack(side="left", padx=(0, 5))
        self._video_entry.configure(state="disabled")
        self._video_browse_btn = ttk.Button(vid_frame, text="Browse", command=self._browse_video)
        self._video_browse_btn.pack(side="left")
        self._video_browse_btn.configure(state="disabled")

        # Preview canvas
        self._analyzer_canvas = tk.Canvas(frame, bg="#1a1a1a", highlightthickness=0)
        self._analyzer_canvas.pack(fill="both", expand=True, pady=5)
        self._analyzer_canvas.bind("<Configure>", self._on_analyzer_canvas_resize)

        # Placeholder text
        self._analyzer_canvas.create_text(0, 0, text="Click Analyze to generate heatmap",
                                          fill="#666666", font=("", 11), tags="placeholder")

        # Status + progress
        status_frame = ttk.Frame(frame)
        status_frame.pack(fill="x", pady=(0, 5))
        self._analyzer_status = tk.StringVar(value="Ready")
        ttk.Label(status_frame, textvariable=self._analyzer_status, font=("", 9)).pack(side="left")
        self._analyzer_progress = ttk.Progressbar(status_frame, mode="determinate",
                                                   length=200, maximum=100)
        self._analyzer_progress.pack(side="right")

        # Settings panel
        settings = ttk.LabelFrame(frame, text="Heatmap Settings", padding="5")
        settings.pack(fill="x", pady=(0, 5))

        # Sample rate
        r0 = ttk.Frame(settings)
        r0.pack(fill="x", pady=2)
        ttk.Label(r0, text="Sample rate (every Nth frame):").pack(side="left")
        self._sample_rate_var = tk.IntVar(value=1)
        ttk.Scale(r0, from_=1, to=50, variable=self._sample_rate_var, orient="horizontal",
                  length=150).pack(side="right")

        # Ignore start/end frames
        r0b = ttk.Frame(settings)
        r0b.pack(fill="x", pady=2)
        ttk.Label(r0b, text="Ignore start/end frames:").pack(side="left")
        self._ignore_frames_var = tk.IntVar(value=0)
        ttk.Scale(r0b, from_=0, to=100, variable=self._ignore_frames_var, orient="horizontal",
                  length=150).pack(side="right")

        # Opacity
        r1 = ttk.Frame(settings)
        r1.pack(fill="x", pady=2)
        ttk.Label(r1, text="Opacity (%):").pack(side="left")
        self._opacity_var = tk.IntVar(value=50)
        ttk.Scale(r1, from_=0, to=100, variable=self._opacity_var, orient="horizontal",
                  length=150, command=lambda v: self._schedule_render()).pack(side="right")

        # Threshold
        r2 = ttk.Frame(settings)
        r2.pack(fill="x", pady=2)
        ttk.Label(r2, text="Threshold (noise filter):").pack(side="left")
        self._threshold_var = tk.IntVar(value=10)
        ttk.Scale(r2, from_=0, to=50, variable=self._threshold_var, orient="horizontal",
                  length=150, command=lambda v: self._schedule_render()).pack(side="right")

        # Contrast (low-end cutoff)
        r2b = ttk.Frame(settings)
        r2b.pack(fill="x", pady=2)
        ttk.Label(r2b, text="Contrast (cut low heat %):").pack(side="left")
        self._contrast_var = tk.IntVar(value=0)
        ttk.Scale(r2b, from_=0, to=90, variable=self._contrast_var, orient="horizontal",
                  length=150, command=lambda v: self._schedule_render()).pack(side="right")

        # Blur
        r3 = ttk.Frame(settings)
        r3.pack(fill="x", pady=2)
        ttk.Label(r3, text="Blur:").pack(side="left")
        self._blur_var = tk.IntVar(value=5)
        ttk.Scale(r3, from_=0, to=30, variable=self._blur_var, orient="horizontal",
                  length=150, command=lambda v: self._schedule_render()).pack(side="right")

        # Colormap
        r4 = ttk.Frame(settings)
        r4.pack(fill="x", pady=2)
        ttk.Label(r4, text="Colormap:").pack(side="left")
        self._colormap_var = tk.StringVar(value="Hot")
        cm_combo = ttk.Combobox(r4, textvariable=self._colormap_var, width=10,
                                values=["Hot", "Jet", "Inferno", "Cyan"], state="readonly")
        cm_combo.pack(side="right")
        cm_combo.bind("<<ComboboxSelected>>", lambda e: self._schedule_render())

        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", pady=(5, 0))
        ttk.Button(btn_frame, text="Analyze", command=self._start_analysis).pack(side="left", padx=(0, 5))
        ttk.Button(btn_frame, text="Save Image", command=self._save_heatmap_image).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Clear", command=self._clear_analyzer).pack(side="left", padx=5)

    def _on_source_change(self):
        """Toggle video file entry based on source selection"""
        if self._analyzer_source.get() == "video":
            self._video_entry.configure(state="normal")
            self._video_browse_btn.configure(state="normal")
        else:
            self._video_entry.configure(state="disabled")
            self._video_browse_btn.configure(state="disabled")

    def _browse_video(self):
        """Browse for a video file"""
        path = filedialog.askopenfilename(
            initialdir=self.work_dir,
            filetypes=[("MP4 files", "*.mp4"), ("All video", "*.mp4 *.mov *.avi *.mkv"),
                       ("All files", "*.*")]
        )
        if path:
            self._video_path_var.set(path)

    def _on_analyzer_canvas_resize(self, event=None):
        """Re-center placeholder and re-render heatmap on canvas resize"""
        w = self._analyzer_canvas.winfo_width()
        h = self._analyzer_canvas.winfo_height()
        self._analyzer_canvas.coords("placeholder", w // 2, h // 2)
        if self._heatmap_base is not None:
            self._schedule_render()

    def _schedule_render(self):
        """Debounced heatmap re-render (50ms)"""
        if self._render_after_id is not None:
            self.root.after_cancel(self._render_after_id)
        self._render_after_id = self.root.after(50, self._render_heatmap)

    @staticmethod
    def _build_colormap_lut(name):
        """Build 256-entry R, G, B lookup tables for a colormap"""
        r_lut = [0] * 256
        g_lut = [0] * 256
        b_lut = [0] * 256

        for i in range(256):
            t = i / 255.0

            if name == "Hot":
                # black -> red -> yellow -> white
                r = min(1.0, t * 2.5)
                g = max(0.0, min(1.0, (t - 0.4) * 2.5))
                b = max(0.0, min(1.0, (t - 0.7) * 3.33))
            elif name == "Jet":
                # blue -> cyan -> green -> yellow -> red
                if t < 0.125:
                    r, g, b = 0, 0, 0.5 + t * 4
                elif t < 0.375:
                    r, g, b = 0, (t - 0.125) * 4, 1.0
                elif t < 0.625:
                    r, g, b = (t - 0.375) * 4, 1.0, 1.0 - (t - 0.375) * 4
                elif t < 0.875:
                    r, g, b = 1.0, 1.0 - (t - 0.625) * 4, 0
                else:
                    r, g, b = 1.0 - (t - 0.875) * 4, 0, 0
            elif name == "Inferno":
                # black -> purple -> red -> orange -> yellow
                if t < 0.25:
                    r = t * 2
                    g = 0
                    b = t * 3
                elif t < 0.5:
                    r = 0.5 + (t - 0.25) * 2
                    g = 0
                    b = 0.75 - (t - 0.25) * 3
                elif t < 0.75:
                    r = 1.0
                    g = (t - 0.5) * 3.2
                    b = 0
                else:
                    r = 1.0
                    g = 0.8 + (t - 0.75) * 0.8
                    b = (t - 0.75) * 4
            else:  # Cyan
                # black -> dark cyan -> cyan -> white
                r = max(0.0, min(1.0, (t - 0.5) * 2))
                g = min(1.0, t * 1.5)
                b = min(1.0, t * 1.5)

            r_lut[i] = max(0, min(255, int(r * 255)))
            g_lut[i] = max(0, min(255, int(g * 255)))
            b_lut[i] = max(0, min(255, int(b * 255)))

        return r_lut, g_lut, b_lut

    def _start_analysis(self):
        """Start motion analysis based on selected source"""
        if self._analysis_running:
            self._analysis_cancel = True
            self._analyzer_status.set("Cancelling...")
            return

        source = self._analyzer_source.get()
        if source == "sequence":
            if not self.file_list:
                messagebox.showerror("No Images",
                    "No image files loaded. Load a folder in the Creator tab first.")
                return
            target = self._run_analysis_images
        else:
            video_path = self._video_path_var.get()
            if not video_path or not os.path.isfile(video_path):
                messagebox.showerror("No Video", "Please select a valid video file.")
                return
            target = self._run_analysis_video

        # Clear previous results so old base image doesn't persist
        self._heatmap_base = None
        self._heatmap_raw = None
        self._heatmap_photo = None
        self._analyzer_canvas.delete("all")
        self._analyzer_progress['value'] = 0

        self._analysis_cancel = False
        self._analysis_running = True
        threading.Thread(target=target, daemon=True).start()

    def _load_frame_as_grayscale(self, path, max_size=960):
        """Load a frame as grayscale, resized to max_size on longest side"""
        try:
            if path.lower().endswith(".cr3"):
                cmd = f'exiftool -b -JpgFromRaw "{self.rt.to_path(path)}"'
                result = self.rt.run(cmd, capture_output=True, timeout=30)
                if result.returncode != 0 or not result.stdout:
                    return None
                img = Image.open(io.BytesIO(result.stdout))
            else:
                img = Image.open(path)

            img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            return img.convert("L")
        except Exception:
            return None

    def _load_frame_as_color(self, path, target_size):
        """Load a frame as RGBA at target_size"""
        try:
            if path.lower().endswith(".cr3"):
                cmd = f'exiftool -b -JpgFromRaw "{self.rt.to_path(path)}"'
                result = self.rt.run(cmd, capture_output=True, timeout=30)
                if result.returncode != 0 or not result.stdout:
                    return None
                img = Image.open(io.BytesIO(result.stdout))
            else:
                img = Image.open(path)

            img = img.resize(target_size, Image.Resampling.LANCZOS)
            return img.convert("RGBA")
        except Exception:
            return None

    def _run_analysis_images(self):
        """Analyze motion from image sequence (background thread)"""
        try:
            range_start, range_end = self.range_slider.get()
            files = self.file_list[range_start - 1:range_end]
            ignore_n = self._ignore_frames_var.get()
            if ignore_n > 0 and len(files) > ignore_n * 2:
                files = files[ignore_n:-ignore_n]
            sample_rate = self._sample_rate_var.get()
            sampled = files[::sample_rate]

            if len(sampled) < 2:
                self.root.after(0, lambda: messagebox.showerror("Too Few Frames",
                    f"Only {len(sampled)} frame(s) after sampling. "
                    "Lower the sample rate or select more frames."))
                self._analysis_running = False
                return

            total = len(sampled)
            mid_idx = total // 2
            self.root.after(0, lambda: self._analyzer_status.set(f"Analyzing {total} frames..."))

            accumulator = None
            prev_gray = None
            base_img = None

            for i, fpath in enumerate(sampled):
                if self._analysis_cancel:
                    self.root.after(0, lambda: self._analyzer_status.set("Cancelled"))
                    self._analysis_running = False
                    return

                pct = int((i + 1) / total * 100)
                self.root.after(0, lambda p=pct, idx=i: (
                    self._analyzer_progress.__setitem__('value', p),
                    self._analyzer_status.set(f"Frame {idx + 1}/{total}")
                ))

                gray = self._load_frame_as_grayscale(fpath)
                if gray is None:
                    continue

                if i == mid_idx:
                    base_img = self._load_frame_as_color(fpath, gray.size)

                if prev_gray is not None and prev_gray.size == gray.size:
                    diff = ImageChops.difference(prev_gray, gray)
                    # Binary: did this pixel move (change > noise floor)?
                    binary = diff.point(lambda p: 1 if p > 10 else 0)
                    if accumulator is None:
                        accumulator = binary
                    else:
                        accumulator = ImageChops.add(accumulator, binary)

                prev_gray = gray

            if accumulator is None or base_img is None:
                self.root.after(0, lambda: self._analyzer_status.set("No motion detected"))
                self._analysis_running = False
                return

            self._heatmap_raw = accumulator
            self._heatmap_base = base_img
            self.root.after(0, self._render_heatmap)
            self.root.after(0, lambda: self._analyzer_status.set("Analysis complete"))
            self.root.after(0, lambda: self._analyzer_progress.__setitem__('value', 100))

        except Exception as e:
            self.root.after(0, lambda: self._analyzer_status.set(f"Error: {str(e)}"))
        finally:
            self._analysis_running = False

    def _run_analysis_video(self):
        """Analyze motion from video file (background thread)"""
        tmp_dir_win = os.path.join(self.work_dir, "_heatmap_temp")
        shell_tmp = self.rt.to_path(tmp_dir_win)

        try:
            video_path = self._video_path_var.get()
            shell_video = self.rt.to_path(video_path)
            self._ensure_wsl_drive(shell_video)
            sample_rate = self._sample_rate_var.get()

            self.root.after(0, lambda: self._analyzer_status.set(
                "Extracting frames from video..."))

            prep_cmd = f'rm -rf "{shell_tmp}" && mkdir -p "{shell_tmp}"'
            self.rt.run(prep_cmd, capture_output=True, timeout=10)

            extract_cmd = (f'ffmpeg -i "{shell_video}" '
                           f'-q:v 2 "{shell_tmp}/frame_%06d.jpg"')
            result = self.rt.run(extract_cmd, capture_output=True, text=True, timeout=600)

            if self._analysis_cancel:
                self.rt.run(f'rm -rf "{shell_tmp}"', capture_output=True)
                self.root.after(0, lambda: self._analyzer_status.set("Cancelled"))
                self._analysis_running = False
                return

            # Find extracted frames
            all_frames = sorted(glob.glob(os.path.join(tmp_dir_win, "frame_*.jpg")))

            if len(all_frames) == 0:
                err = result.stderr[-500:] if result.stderr else "Unknown error"
                self.rt.run(f'rm -rf "{shell_tmp}"', capture_output=True)
                self.root.after(0, lambda e=err: messagebox.showerror("Extraction Failed",
                    f"ffmpeg could not extract frames from video.\n\n{e}"))
                self._analysis_running = False
                return

            # Trim start/end frames (camera movement), then subsample
            ignore_n = self._ignore_frames_var.get()
            if ignore_n > 0 and len(all_frames) > ignore_n * 2:
                all_frames = all_frames[ignore_n:-ignore_n]
            frames = all_frames[::sample_rate]

            if len(frames) < 2:
                self.rt.run(f'rm -rf "{shell_tmp}"', capture_output=True)
                self.root.after(0, lambda n=len(frames), sr=sample_rate: messagebox.showerror(
                    "Too Few Frames",
                    f"Only {n} frame(s) after sampling every {sr}. "
                    "Lower the sample rate or use a longer video."))
                self._analysis_running = False
                return

            total = len(frames)
            mid_idx = total // 2
            self.root.after(0, lambda t=total: self._analyzer_status.set(
                f"Computing heatmap from {t} of {len(all_frames)} frames..."))

            accumulator = None
            prev_gray = None
            base_img = None

            for i, frame_path in enumerate(frames):
                if self._analysis_cancel:
                    break

                pct = int((i + 1) / total * 100)
                self.root.after(0, lambda p=pct, idx=i, t=total: (
                    self._analyzer_progress.__setitem__('value', p),
                    self._analyzer_status.set(f"Processing {idx + 1}/{t}")
                ))

                try:
                    img = Image.open(frame_path)
                    img.thumbnail((960, 960), Image.Resampling.LANCZOS)

                    if i == mid_idx:
                        base_img = img.convert("RGBA")

                    gray = img.convert("L")
                except Exception:
                    continue

                if prev_gray is not None and prev_gray.size == gray.size:
                    diff = ImageChops.difference(prev_gray, gray)
                    # Binary: did this pixel move (change > noise floor)?
                    binary = diff.point(lambda p: 1 if p > 10 else 0)
                    if accumulator is None:
                        accumulator = binary
                    else:
                        accumulator = ImageChops.add(accumulator, binary)

                prev_gray = gray

            # Cleanup temp dir
            self.rt.run(f'rm -rf "{shell_tmp}"', capture_output=True)

            if self._analysis_cancel:
                self.root.after(0, lambda: self._analyzer_status.set("Cancelled"))
                self._analysis_running = False
                return

            if accumulator is None or base_img is None:
                self.root.after(0, lambda: self._analyzer_status.set("No motion detected"))
                self._analysis_running = False
                return

            self._heatmap_raw = accumulator
            self._heatmap_base = base_img
            self.root.after(0, self._render_heatmap)
            self.root.after(0, lambda: self._analyzer_status.set("Analysis complete"))
            self.root.after(0, lambda: self._analyzer_progress.__setitem__('value', 100))

        except Exception as e:
            # Cleanup on error
            self.rt.run(f'rm -rf "{shell_tmp}"', capture_output=True)
            self.root.after(0, lambda: self._analyzer_status.set(f"Error: {str(e)}"))
        finally:
            self._analysis_running = False

    def _render_heatmap(self):
        """Render heatmap overlay from cached data onto canvas"""
        if self._heatmap_raw is None or self._heatmap_base is None:
            return

        heatmap = self._heatmap_raw.copy()

        # Apply blur
        blur_val = self._blur_var.get()
        if blur_val > 0:
            heatmap = heatmap.filter(ImageFilter.GaussianBlur(radius=blur_val))

        # Apply threshold
        threshold = self._threshold_var.get()
        if threshold > 0:
            heatmap = heatmap.point(lambda p: p if p >= threshold else 0)

        # Normalize to 0-255
        lo, hi = heatmap.getextrema()
        if hi > 0:
            heatmap = heatmap.point(lambda p: int(p * 255.0 / hi))

        # Apply contrast (cut low-end percentage, re-stretch remainder to full range)
        contrast = self._contrast_var.get()
        if contrast > 0:
            cutoff = int(contrast * 255 / 100)
            span = 255 - cutoff
            if span > 0:
                heatmap = heatmap.point(
                    lambda p, c=cutoff, s=span: int((p - c) * 255.0 / s) if p > c else 0)

        # Apply colormap
        r_lut, g_lut, b_lut = self._build_colormap_lut(self._colormap_var.get())
        r_ch = heatmap.point(r_lut)
        g_ch = heatmap.point(g_lut)
        b_ch = heatmap.point(b_lut)

        # Build alpha channel from intensity * opacity
        opacity = self._opacity_var.get() / 100.0
        alpha = heatmap.point(lambda p: int(p * opacity))

        # Merge into RGBA overlay
        overlay = Image.merge("RGBA", (r_ch, g_ch, b_ch, alpha))

        # Composite over base
        result = self._heatmap_base.copy()
        result = Image.alpha_composite(result, overlay)

        # Fit to canvas
        canvas_w = self._analyzer_canvas.winfo_width()
        canvas_h = self._analyzer_canvas.winfo_height()
        if canvas_w < 10 or canvas_h < 10:
            return

        display = result.copy()
        display.thumbnail((canvas_w, canvas_h), Image.Resampling.LANCZOS)

        self._heatmap_photo = ImageTk.PhotoImage(display)
        self._analyzer_canvas.delete("all")
        self._analyzer_canvas.create_image(canvas_w // 2, canvas_h // 2,
                                           anchor="center", image=self._heatmap_photo)

    def _render_heatmap_full(self):
        """Render heatmap at full working resolution (for saving)"""
        if self._heatmap_raw is None or self._heatmap_base is None:
            return None

        heatmap = self._heatmap_raw.copy()

        blur_val = self._blur_var.get()
        if blur_val > 0:
            heatmap = heatmap.filter(ImageFilter.GaussianBlur(radius=blur_val))

        threshold = self._threshold_var.get()
        if threshold > 0:
            heatmap = heatmap.point(lambda p: p if p >= threshold else 0)

        lo, hi = heatmap.getextrema()
        if hi > 0:
            heatmap = heatmap.point(lambda p: int(p * 255.0 / hi))

        contrast = self._contrast_var.get()
        if contrast > 0:
            cutoff = int(contrast * 255 / 100)
            span = 255 - cutoff
            if span > 0:
                heatmap = heatmap.point(
                    lambda p, c=cutoff, s=span: int((p - c) * 255.0 / s) if p > c else 0)

        r_lut, g_lut, b_lut = self._build_colormap_lut(self._colormap_var.get())
        r_ch = heatmap.point(r_lut)
        g_ch = heatmap.point(g_lut)
        b_ch = heatmap.point(b_lut)

        opacity = self._opacity_var.get() / 100.0
        alpha = heatmap.point(lambda p: int(p * opacity))

        overlay = Image.merge("RGBA", (r_ch, g_ch, b_ch, alpha))

        result = self._heatmap_base.copy()
        result = Image.alpha_composite(result, overlay)
        return result

    def _save_heatmap_image(self):
        """Save the current heatmap as a PNG/JPEG"""
        if self._heatmap_raw is None:
            messagebox.showinfo("Nothing to Save", "Run an analysis first.")
            return

        result = self._render_heatmap_full()
        if result is None:
            return

        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        default_name = f"heatmap_{timestamp}.png"
        path = filedialog.asksaveasfilename(
            initialdir=self.work_dir,
            initialfile=default_name,
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ("All files", "*.*")]
        )
        if path:
            if path.lower().endswith((".jpg", ".jpeg")):
                result = result.convert("RGB")
            result.save(path)
            self._analyzer_status.set(f"Saved: {os.path.basename(path)}")

    def _clear_analyzer(self):
        """Clear the analyzer results"""
        self._heatmap_base = None
        self._heatmap_raw = None
        self._heatmap_photo = None
        self._analyzer_canvas.delete("all")
        self._analyzer_canvas.create_text(
            self._analyzer_canvas.winfo_width() // 2,
            self._analyzer_canvas.winfo_height() // 2,
            text="Click Analyze to generate heatmap",
            fill="#666666", font=("", 11), tags="placeholder"
        )
        self._analyzer_progress['value'] = 0
        self._analyzer_status.set("Ready")


if __name__ == "__main__":
    root = tk.Tk()
    app = TimelapseGUI(root)
    root.mainloop()
