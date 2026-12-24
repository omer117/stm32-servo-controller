.DEFAULT_GOAL := all

CC = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
SIZE = arm-none-eabi-size

TARGET = firmware
BUILD_DIR = build

LDSCRIPT = firmware/startup/STM32F446RE.ld

CFLAGS = -mcpu=cortex-m4 -mthumb \
       -std=c11 -Wall -Wextra \
       -g -O0 -ffreestanding \
       -ffunction-sections -fdata-sections \
       -I firmware/include


LDFLAGS = -mcpu=cortex-m4 -mthumb \
       -T $(LDSCRIPT) \
       -nostdlib \
       -Wl,--gc-sections 
       
SRCS = firmware/src/main.c \
       firmware/startup/startup.c \
       firmware/drivers/rcc.c \
       firmware/drivers/gpio.c \
       firmware/drivers/timer.c \
       firmware/drivers/servo.c \
       firmware/drivers/uart.c \
       firmware/drivers/nvic.c \
       firmware/drivers/exti.c \ 
       firmware/src/ring_buffer.c

       

OBJS = $(patsubst %.c,$(BUILD_DIR)/%.o,$(SRCS))

$(BUILD_DIR)/%.o: %.c
	mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/$(TARGET).elf: $(OBJS) $(LDSCRIPT)
	$(CC) $(LDFLAGS) $(OBJS) -o $@

$(BUILD_DIR)/$(TARGET).bin: $(BUILD_DIR)/$(TARGET).elf
	$(OBJCOPY) -O binary $< $@

all: $(BUILD_DIR)/$(TARGET).elf $(BUILD_DIR)/$(TARGET).bin
	$(SIZE) $(BUILD_DIR)/$(TARGET).elf

clean:
	rm -rf $(BUILD_DIR)

.PHONY: all clean