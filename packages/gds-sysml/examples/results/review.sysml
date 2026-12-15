// Proposal only. Load with the source matching this SHA-256.
// 4375deaf52c464204d3a156945cd8cf807f6e688084a3ef76814277ed08567fd
package GDSReview {
    private import ScalarValues::*;
    attribute feasible : Boolean = true;
    // Selected Thermostat::highGain
    attribute proposedGain : Real = 2.0;
    attribute meanKWh : Real = 15.309843916392941;
    attribute worstErrorC : Real = 1.0003957715485825;
    attribute marginC : Real = Thermostat::toleranceC - worstErrorC;
}
