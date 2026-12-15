// Unit mass, unit spring constant. Semi-implicit Euler, unitless.
package Oscillator {
    private import ScalarValues::*;
    attribute initialPosition : Real = 1.0;
    attribute dt : Real = 0.125;
    calc def Speed {
        in position : Real;
        in velocity : Real;
        return : Real;
        velocity - position * dt
    }
    calc def Location {
        in position : Real;
        in velocity : Real;
        return : Real;
        position + Speed(position, velocity) * dt
    }
}
