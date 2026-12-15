// Energy in Wh per interval. An empty battery leaves demand unmet.
package Battery {
    private import ScalarValues::*;
    attribute initialWh : Real = 12.0;
    attribute loadWh : Real = 5.0;
    calc def Delivered {
        in charge : Real;
        return : Real;
        (if charge < loadWh ? charge else loadWh)
    }
    calc def Remaining {
        in charge : Real;
        return : Real;
        charge - Delivered(charge)
    }
    calc def Unserved {
        in unmet : Real;
        in charge : Real;
        return : Real;
        unmet + (loadWh - Delivered(charge))
    }
}
