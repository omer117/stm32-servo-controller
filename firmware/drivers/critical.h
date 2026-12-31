#ifndef CRITICAL_H
#define CRITICAL_H

#include <stdint.h>

/* Mask interrupts through PRIMASK and return the previous PRIMASK value. */
uint32_t critical_enter(void);

/* Restore the value returned by critical_enter(). Never unmasks unconditionally. */
void critical_exit(uint32_t primask);

#endif /* CRITICAL_H */
