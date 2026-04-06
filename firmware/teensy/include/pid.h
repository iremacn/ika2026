/*
 * Basit PID Kontrolcü
 */

#ifndef IKA_PID_H
#define IKA_PID_H

class PIDController {
public:
    float kp, ki, kd;
    float max_output, min_output;

    PIDController(float p, float i, float d, float min_out, float max_out)
        : kp(p), ki(i), kd(d),
          max_output(max_out), min_output(min_out),
          integral_(0.0f), prev_error_(0.0f) {}

    float compute(float setpoint, float measurement, float dt) {
        float error = setpoint - measurement;

        // Proportional
        float p_term = kp * error;

        // Integral (anti-windup ile)
        integral_ += error * dt;
        float i_max = max_output / (ki + 0.001f);
        if (integral_ > i_max) integral_ = i_max;
        if (integral_ < -i_max) integral_ = -i_max;
        float i_term = ki * integral_;

        // Derivative
        float derivative = (dt > 0.0f) ? (error - prev_error_) / dt : 0.0f;
        float d_term = kd * derivative;
        prev_error_ = error;

        // Toplam çıkış
        float output = p_term + i_term + d_term;
        if (output > max_output) output = max_output;
        if (output < min_output) output = min_output;

        return output;
    }

    void reset() {
        integral_ = 0.0f;
        prev_error_ = 0.0f;
    }

private:
    float integral_;
    float prev_error_;
};

#endif // IKA_PID_H
