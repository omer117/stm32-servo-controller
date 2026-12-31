#include "protocol/dispatcher.h"
#include "services/servo.h"
#include "unity.h"

#include <string.h>

/*
 * Start-up PWM configuration against a register block in RAM. servo_set_angle()
 * writes the real TIM3 address and is not called here.
 */

static TIM_TypeDef tim;

void setUp(void) { memset(&tim, 0, sizeof tim); }
void tearDown(void) {}

/* 135 degrees is 1000 + 50 * 135 / 9 = 1750 us. */
static void test_first_pulse_is_the_initial_angle(void)
{
    servo_pwm_init(&tim, DISPATCHER_INITIAL_ANGLE);

    TEST_ASSERT_EQUAL_UINT32(1750U, tim.CCR1);
    TEST_ASSERT_EQUAL_UINT32(15U, tim.PSC);      /* 16 MHz / 16 = 1 MHz */
    TEST_ASSERT_EQUAL_UINT32(19999U, tim.ARR);   /* 20000 us period */
    TEST_ASSERT_EQUAL_UINT32(1U, tim.CCER & 1U); /* channel enabled */
    TEST_ASSERT_EQUAL_UINT32(0U, tim.CR1 & 1U);  /* counter not yet started */
}

static void test_initial_angle_range(void)
{
    servo_pwm_init(&tim, 0U);
    TEST_ASSERT_EQUAL_UINT32(1000U, tim.CCR1);
    servo_pwm_init(&tim, 180U);
    TEST_ASSERT_EQUAL_UINT32(2000U, tim.CCR1);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_first_pulse_is_the_initial_angle);
    RUN_TEST(test_initial_angle_range);
    return UNITY_END();
}
