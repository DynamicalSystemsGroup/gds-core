// One tick per minute. Overflow leaves the tank.
package Tank {
    private import ScalarValues::*;
    attribute initialL : Real = 4.0;
    attribute capacityL : Real = 10.0;
    attribute inflowL : Real = 3.0;
    attribute demandL : Real = 1.0;

    calc def Stored {
        in volume : Real;
        return : Real;
        (if volume + inflowL - demandL > capacityL ?
            capacityL else volume + inflowL - demandL)
    }
    calc def Spilled {
        in volume : Real;
        in spill : Real;
        return : Real;
        spill + (volume + inflowL - demandL - Stored(volume))
    }
}
