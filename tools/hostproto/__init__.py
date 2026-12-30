"""Host side of the binary UART protocol (docs/protocol/protocol_specification.md).

frames    : CRC, encoding, incremental decoding
client    : Stop-and-Wait client with the recovery step
transport : serial port access (pyserial)
sim       : the firmware built for the host, behind the same transport interface
cli       : command line, ``python -m tools.hostproto``
"""
