package Threshold {
    private import ScalarValues::*;
    calc def Limited {
        in level : Real;
        return : Real;
        (if level >= 10.0 ? 10.0 else level)
    }
}
