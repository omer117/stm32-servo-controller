#include "drivers/systick.h"
#include "unity.h"

#include <string.h>

static SysTick_TypeDef regs;

void setUp(void) { memset(&regs, 0, sizeof regs); }
void tearDown(void) {}

/* 16 MHz / 1000 Hz = 16000 clocks per tick; the counter runs reload..0. */
static void test_configure_16mhz(void)
{
    regs.CVR = 1234U;

    TEST_ASSERT_TRUE(systick_configure(&regs, 16000000U));

    TEST_ASSERT_EQUAL_UINT32(15999U, regs.RVR);
    TEST_ASSERT_EQUAL_UINT32(0U, regs.CVR);
    TEST_ASSERT_EQUAL_HEX32(0x7U, regs.CSR); /* ENABLE | TICKINT | CLKSOURCE */
}

static void test_configure_rejects_unrepresentable_reload(void)
{
    TEST_ASSERT_FALSE(systick_configure(&regs, 999U));         /* reload -1 */
    TEST_ASSERT_FALSE(systick_configure(&regs, 1000U));        /* reload 0 never fires */
    TEST_ASSERT_EQUAL_UINT32(0U, regs.CSR);
    TEST_ASSERT_EQUAL_UINT32(0U, regs.RVR);
}

/* The largest uint32_t clock still gives a reload that fits 24 bits. */
static void test_configure_maximum_clock(void)
{
    TEST_ASSERT_TRUE(systick_configure(&regs, 0xFFFFFFFFU));
    TEST_ASSERT_EQUAL_UINT32(4294966U, regs.RVR);
    TEST_ASSERT_TRUE(regs.RVR <= 0x00FFFFFFU);
}

static void test_each_interrupt_adds_one_millisecond(void)
{
    const uint32_t start = systick_millis();

    for (uint32_t i = 0U; i < 1000U; i++) {
        SysTick_Handler();
    }

    TEST_ASSERT_EQUAL_UINT32(1000U, systick_millis() - start);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_configure_16mhz);
    RUN_TEST(test_configure_rejects_unrepresentable_reload);
    RUN_TEST(test_configure_maximum_clock);
    RUN_TEST(test_each_interrupt_adds_one_millisecond);
    return UNITY_END();
}
