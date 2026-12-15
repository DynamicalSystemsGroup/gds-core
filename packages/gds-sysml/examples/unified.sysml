// Illustrative single-room model. Temperatures in C, time in hours.
package Thermostat {
    private import ScalarValues::*;
    attribute initialC : Real = 17.0;
    attribute targetC : Real = 21.0;
    attribute toleranceC : Real = 1.5;
    attribute stepHours : Real = 0.5;
    attribute steps : Integer = 12;
    attribute lossKWPerC : Real = 0.1;
    attribute capacityKWhPerC : Real = 2.0;

    // Controller gains in kW per degree C. Nominal is the current design.
    attribute lowGain : Real = 0.5;
    attribute nominalGain : Real = 1.0;
    attribute highGain : Real = 2.0;
    attribute coldC : Real = 0.0;
    attribute mildC : Real = 5.0;
    attribute warmC : Real = 10.0;

    calc def HeatKWh {
        in temp : Real;
        in gain : Real;
        return : Real;
        (if temp < targetC ? gain * (targetC - temp) * stepHours else 0.0)
    }
    calc def NextC {
        in temp : Real;
        in gain : Real;
        in ambient : Real;
        return : Real;
        temp + (HeatKWh(temp, gain) - lossKWPerC * (temp - ambient) * stepHours)
            / capacityKWhPerC
    }
    part room {
        attribute temp : Real = initialC;
        attribute energy : Real = 0.0;
    }
    part experiment {
        attribute gains : Real[3] ordered = (lowGain, nominalGain, highGain);
        attribute weather : Real[3] ordered = (coldC, mildC, warmC);
    }
    requirement def Comfort {
        subject monitoredRoom;
        in finalC : Real;
        require constraint {
            finalC >= targetC - toleranceC and finalC <= targetC + toleranceC
        }
    }
}
