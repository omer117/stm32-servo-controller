#include "servo.h"
#include "timer.h"


static uint16_t servo_angle_to_pulse(uint8_t angle)
{
    if(angle>=180){
        return 2000;
    }
    return 1000+(50*angle/9);
}

void servo_set_angle(uint8_t angle){
    uint16_t pulse = servo_angle_to_pulse(angle);
    timer_pwm_set_pulse(TIM3,pulse);

}