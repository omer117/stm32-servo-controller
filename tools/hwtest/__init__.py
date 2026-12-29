"""Reusable hardware-in-the-loop test helpers (GDB + logic analyzer).

Modules
-------
sr_format : read/write sigrok ``.sr`` session files (PulseView compatible)
fx2lafw   : native capture from FX2 / fx2lafw analyzers via libusb (no sigrok needed)
capture   : backend selection (native fx2lafw or ``sigrok-cli``) -> ``Capture``
pwm       : edge extraction, frequency / pulse width / duty, tolerance model
uart      : 8N1-style UART decoder for a captured channel
target    : firmware build and flash-verification helpers shared by the runners
gdb       : batch GDB helper (call function, read memory) over OpenOCD
report    : JSON / Markdown report helpers
"""
