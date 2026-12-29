#ifndef CRC16_H
#define CRC16_H

#include <stddef.h>
#include <stdint.h>

/* Starting value for a CRC built with crc16_update(). */
#define CRC16_CCITT_INIT 0xFFFFU

/*
 * CRC-16/CCITT-FALSE (CRC-16/IBM-3740), see section 3 of
 * docs/protocol/protocol_specification.md.
 *
 * Poly 0x1021, init 0xFFFF, no input/output reflection, final XOR 0x0000.
 *
 * data may be NULL only when length is 0.
 * In a protocol frame the CRC covers Length, Command ID and Payload, and is
 * sent low byte first; both are the caller's responsibility.
 */
uint16_t crc16_ccitt(const uint8_t *data, size_t length);

/*
 * Add one byte to a running CRC. Start from CRC16_CCITT_INIT; the value after
 * the last byte is the final CRC, equal to crc16_ccitt() over the same bytes.
 */
uint16_t crc16_update(uint16_t crc, uint8_t byte);

#endif /* CRC16_H */
