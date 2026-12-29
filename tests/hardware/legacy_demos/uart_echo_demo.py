import serial

with serial.Serial("COM3", 115200, timeout=2) as port:
    port.reset_input_buffer()

    for value in range(256):
        sent = bytes([value])

        port.write(sent)
        received = port.read(1)

        assert received == sent, (
            f"Expected: {sent.hex()}, "
            f"Received: {received.hex()}"
        )

    print("PASS: All 256 byte values")