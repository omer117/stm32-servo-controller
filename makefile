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
       -I firmware


LDFLAGS = -mcpu=cortex-m4 -mthumb \
       -T $(LDSCRIPT) \
       -nostdlib \
       -Wl,--gc-sections 
       
SRCS = firmware/app/main.c \
       firmware/app/app.c \
       firmware/drivers/systick.c \
       firmware/drivers/critical.c \
       firmware/startup/startup.c \
       firmware/drivers/rcc.c \
       firmware/drivers/gpio.c \
       firmware/drivers/timer.c \
       firmware/services/servo.c \
       firmware/drivers/uart.c \
       firmware/drivers/nvic.c \
       firmware/lib/ring_buffer.c \
       firmware/lib/crc16.c \
       firmware/protocol/parser.c \
       firmware/protocol/protocol.c \
       firmware/protocol/dispatcher.c

       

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

# Stand-alone button -> LED external-interrupt demo (not part of the servo firmware).
# Build with `make demo-button-led`.
DEMO_BUTTON_LED_DIR  = $(BUILD_DIR)/demo-button-led
DEMO_BUTTON_LED_SRCS = firmware/demos/button_led/main.c \
                       firmware/demos/button_led/exti.c \
                       firmware/startup/startup.c \
                       firmware/drivers/rcc.c \
                       firmware/drivers/gpio.c \
                       firmware/drivers/nvic.c
DEMO_BUTTON_LED_OBJS = $(patsubst %.c,$(BUILD_DIR)/%.o,$(DEMO_BUTTON_LED_SRCS))

$(DEMO_BUTTON_LED_DIR)/demo-button-led.elf: $(DEMO_BUTTON_LED_OBJS) $(LDSCRIPT)
	mkdir -p $(dir $@)
	$(CC) $(LDFLAGS) $(DEMO_BUTTON_LED_OBJS) -o $@

demo-button-led: $(DEMO_BUTTON_LED_DIR)/demo-button-led.elf
	$(SIZE) $<

clean:
	rm -rf $(BUILD_DIR)

# ---------------------------------------------------------------------------
# Host unit tests (Unity). Separate from the firmware build: native gcc,
# own build dir, no STM32 required. Run with `make test`.
#
# Add a test: create tests/unit/test_<name>.c, then add <name> to UNIT_TESTS
# and set UNIT_SRCS_<name> to the real project sources it exercises.
# ---------------------------------------------------------------------------
HOST_CC    ?= gcc
UNIT_DIR    = tests/unit
UNIT_BUILD  = $(BUILD_DIR)/unit
UNITY_DIR   = third_party/unity/src
# UNITY_EXCLUDE_SETJMP_H: Unity's longjmp-based abort crashes silently (exit 127) on
# MSYS2 UCRT64 gcc; without it a failed assert simply returns from the test function.
UNIT_CFLAGS = -std=c11 -Wall -Wextra -g -O0 -DUNITY_EXCLUDE_SETJMP_H -I $(UNITY_DIR) -I firmware

UNIT_TESTS = ring_buffer crc16 parser protocol dispatcher systick uart servo

UNIT_SRCS_ring_buffer = firmware/lib/ring_buffer.c
UNIT_SRCS_crc16       = firmware/lib/crc16.c
UNIT_SRCS_parser      = firmware/protocol/parser.c firmware/lib/crc16.c
UNIT_SRCS_protocol    = firmware/protocol/protocol.c firmware/lib/crc16.c
UNIT_SRCS_dispatcher  = firmware/protocol/dispatcher.c
UNIT_SRCS_systick     = firmware/drivers/systick.c
UNIT_SRCS_uart        = firmware/drivers/uart.c firmware/lib/ring_buffer.c \
                        firmware/drivers/systick.c
UNIT_SRCS_servo       = firmware/services/servo.c firmware/drivers/timer.c

$(UNIT_BUILD)/test_%.exe: $(UNIT_DIR)/test_%.c $(UNITY_DIR)/unity.c
	mkdir -p $(UNIT_BUILD)
	$(HOST_CC) $(UNIT_CFLAGS) $< $(UNITY_DIR)/unity.c $(UNIT_SRCS_$*) -o $@

run-test-%: $(UNIT_BUILD)/test_%.exe
	./$<

# Host software integration test: ring buffer -> parser -> dispatcher -> serializer.
# Run alone with `make test-integration`; `make test` includes it.
INTEGRATION_BUILD = $(BUILD_DIR)/integration
INTEGRATION_EXE   = $(INTEGRATION_BUILD)/test_protocol_path.exe
INTEGRATION_SRCS  = firmware/lib/ring_buffer.c firmware/lib/crc16.c \
                    firmware/protocol/parser.c firmware/protocol/protocol.c \
                    firmware/protocol/dispatcher.c

$(INTEGRATION_EXE): tests/integration/test_protocol_path.c $(INTEGRATION_SRCS) $(UNITY_DIR)/unity.c
	mkdir -p $(INTEGRATION_BUILD)
	$(HOST_CC) $(UNIT_CFLAGS) $^ -o $@

# The application layer with the real UART interrupt body.
APP_EXE  = $(INTEGRATION_BUILD)/test_app.exe
APP_SRCS = firmware/app/app.c firmware/drivers/uart.c firmware/drivers/systick.c \
           $(INTEGRATION_SRCS)

$(APP_EXE): tests/integration/test_app.c $(APP_SRCS) $(UNITY_DIR)/unity.c
	mkdir -p $(INTEGRATION_BUILD)
	$(HOST_CC) $(UNIT_CFLAGS) $^ -o $@

test-integration: $(INTEGRATION_EXE) $(APP_EXE)
	./$(INTEGRATION_EXE)
	./$(APP_EXE)

test: $(addprefix run-test-,$(UNIT_TESTS)) test-integration

.PHONY: all clean test test-integration demo-button-led