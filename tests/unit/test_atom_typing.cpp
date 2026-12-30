// Vynax unit tests: XS atom typing.
//
// Atom typing decides which scoring terms apply to which pair. Get it wrong
// and the energies stay plausible while the physics quietly stops being the
// physics that was published — no crash, no warning.

#include <gtest/gtest.h>

#include <string>

#include "atom_constants.h"

namespace {

TEST(XsAtomTyping, HydrophobicSetIsExactlyTheCarbonsAndHalogens) {
	// Asserted as a complete partition rather than a few spot checks: adding a
	// type to the hydrophobic set changes every hydrophobic term in every
	// docking, so the test should fail when the set changes, not only when a
	// particular member is removed.
	const sz hydrophobic[] = {
		XS_TYPE_C_H, XS_TYPE_F_H, XS_TYPE_Cl_H, XS_TYPE_Br_H, XS_TYPE_I_H,
	};

	for (sz t = 0; t < XS_TYPE_SIZE; ++t) {
		bool expected = false;
		for (const sz h : hydrophobic) {
			if (t == h) { expected = true; break; }
		}
		EXPECT_EQ(xs_is_hydrophobic(t), expected) << "xs type " << t;
	}
}

TEST(XsAtomTyping, DonorsAndAcceptorsAreDistinguished) {
	EXPECT_TRUE(xs_is_donor(XS_TYPE_N_D));
	EXPECT_TRUE(xs_is_donor(XS_TYPE_N_DA));
	EXPECT_TRUE(xs_is_donor(XS_TYPE_O_DA));
	EXPECT_FALSE(xs_is_donor(XS_TYPE_N_A));
	EXPECT_FALSE(xs_is_donor(XS_TYPE_O_A));
	EXPECT_FALSE(xs_is_donor(XS_TYPE_C_H));

	EXPECT_TRUE(xs_is_acceptor(XS_TYPE_N_A));
	EXPECT_TRUE(xs_is_acceptor(XS_TYPE_N_DA));
	EXPECT_TRUE(xs_is_acceptor(XS_TYPE_O_A));
	EXPECT_TRUE(xs_is_acceptor(XS_TYPE_O_DA));
	EXPECT_FALSE(xs_is_acceptor(XS_TYPE_N_D));
	EXPECT_FALSE(xs_is_acceptor(XS_TYPE_C_H));
}

TEST(XsAtomTyping, DonorAcceptorTypesAreBoth) {
	for (const sz t : {XS_TYPE_N_DA, XS_TYPE_O_DA}) {
		EXPECT_TRUE(xs_is_donor(t)) << "type " << t;
		EXPECT_TRUE(xs_is_acceptor(t)) << "type " << t;
		EXPECT_TRUE(xs_donor_acceptor(t, t)) << "type " << t;
	}
}

TEST(XsAtomTyping, HBondPairingRequiresOneOfEach) {
	EXPECT_TRUE(xs_h_bond_possible(XS_TYPE_N_D, XS_TYPE_O_A));
	EXPECT_TRUE(xs_h_bond_possible(XS_TYPE_O_A, XS_TYPE_N_D));

	EXPECT_FALSE(xs_h_bond_possible(XS_TYPE_N_D, XS_TYPE_N_D));
	EXPECT_FALSE(xs_h_bond_possible(XS_TYPE_O_A, XS_TYPE_O_A));
	EXPECT_FALSE(xs_h_bond_possible(XS_TYPE_C_H, XS_TYPE_C_H));
	EXPECT_FALSE(xs_h_bond_possible(XS_TYPE_C_H, XS_TYPE_O_A));
}

TEST(XsAtomTyping, RealAtomTypesHavePlausibleRadii) {
	// Only the first 19 types are real elements. Everything above is a
	// macrocycle closure atom (CG*) or a glue pseudo-atom (G*, W), and those
	// are covered separately below — see MacrocycleRadiiAreMisassigned.
	for (sz t = 0; t < XS_TYPE_C_H_CG0; ++t) {
		EXPECT_GT(xs_radius(t), 0.0) << "xs type " << t;
		EXPECT_LT(xs_radius(t), 5.0) << "xs type " << t;
	}
}

// THIS TEST PINS A BUG that is still the default. It asserts what the code
// does, not what it should do.
//
// `xs_vdw_radii` is written in the order
//
//     C_H_CG0 C_P_CG0 C_H_CG1 C_P_CG1 C_H_CG2 C_P_CG2 C_H_CG3 C_P_CG3
//     G0 G1 G2 G3 W
//
// while the XS_TYPE_* constants it is indexed by interleave the glue atoms:
//
//     C_H_CG0 C_P_CG0 G0 C_H_CG1 C_P_CG1 G1 C_H_CG2 C_P_CG2 G2
//     C_H_CG3 C_P_CG3 G3 W
//
// The two orders agree only at indices 19, 20, 30 and 31, and at 27 by
// coincidence. The result is that four types get another type's radius:
//
//     G0        1.9 instead of 0.0    (glue atom given a carbon's radius)
//     G1        1.9 instead of 0.0
//     C_H_CG3   0.0 instead of 1.9    (ring-closure carbon given no radius)
//     C_P_CG3   0.0 instead of 1.9
//
// The same mis-ordering is present in `xs_vinardo_vdw_radii`.
//
// These types are assigned to real atoms during macrocycle docking
// (`model.cpp:441`), and `xs_radius` feeds `optimal_distance`, which every
// Vina scoring term is built on. So the values are reachable, and a macrocycle
// result computed with them is not the result the parameters describe.
//
// Inherited from AutoDock Vina 1.2.7 — not introduced by Vynax, and still
// present in upstream/develop as of 2026-12-30.
//
// `VYNAX_FIX_MACROCYCLE_RADII=ON` builds the corrected order (#70). It is OFF
// by default, so this test asserts the mis-assignment in a default build and
// the corrected values in an opted-in one. Both branches are pinned on
// purpose: the point is that neither order can change by accident, and that a
// reader can see exactly which four values the option moves.
//
// The default does not move until somebody measures what correcting it does to
// macrocycle docking. That needs a macrocycle dataset, and there is none.
TEST(XsAtomTyping, MacrocycleRadiiAreMisassigned) {
#ifdef VYNAX_FIX_MACROCYCLE_RADII
	// The four the option moves.
	EXPECT_EQ(xs_radius(XS_TYPE_G0), 0.0);
	EXPECT_EQ(xs_radius(XS_TYPE_G1), 0.0);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H_CG3), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P_CG3), 1.9);

	// The ones that were already right, still right: a fix that moved these
	// would be a different change from the one this option claims to make.
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H_CG0), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P_CG0), 1.9);
	EXPECT_EQ(xs_radius(XS_TYPE_G2), 0.0);
	EXPECT_EQ(xs_radius(XS_TYPE_G3), 0.0);
	EXPECT_EQ(xs_radius(XS_TYPE_W), 0.0);

	// Types 19 and 22 are the ones the grouped order pushed apart; check the
	// whole interleaved run rather than only its ends.
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H_CG1), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P_CG1), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H_CG2), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P_CG2), 1.9);

	EXPECT_EQ(xs_vinardo_radius(XS_TYPE_G0), 0.0);
	EXPECT_DOUBLE_EQ(xs_vinardo_radius(XS_TYPE_C_H_CG3), 2.0);
	return;
#endif
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_G0), 1.9);       // should be 0.0
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_G1), 1.9);       // should be 0.0
	EXPECT_EQ(xs_radius(XS_TYPE_C_H_CG3), 0.0);         // should be 1.9
	EXPECT_EQ(xs_radius(XS_TYPE_C_P_CG3), 0.0);         // should be 1.9

	// Correct by position, and worth pinning so a future fix is seen to move
	// all of them rather than only the obviously wrong ones.
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H_CG0), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P_CG0), 1.9);
	EXPECT_EQ(xs_radius(XS_TYPE_G2), 0.0);
	EXPECT_EQ(xs_radius(XS_TYPE_G3), 0.0);
	EXPECT_EQ(xs_radius(XS_TYPE_W), 0.0);

	// The Vinardo table carries the same mis-ordering.
	EXPECT_DOUBLE_EQ(xs_vinardo_radius(XS_TYPE_G0), 2.0);
	EXPECT_EQ(xs_vinardo_radius(XS_TYPE_C_H_CG3), 0.0);
}

TEST(XsAtomTyping, ExactRadii) {
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_H), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_C_P), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_N_D), 1.8);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_O_A), 1.7);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_S_P), 2.0);
	EXPECT_DOUBLE_EQ(xs_radius(XS_TYPE_P_P), 2.1);
}

TEST(AdAtomTyping, NamesRoundTripThroughStringToAdType) {
	for (sz t = 0; t < AD_TYPE_SIZE; ++t) {
		const std::string name = ad_type_property(t).name;
		ASSERT_FALSE(name.empty()) << "ad type " << t;
		EXPECT_EQ(string_to_ad_type(name), t) << "ad type " << t << " named " << name;
	}
}

TEST(AdAtomTyping, UnknownNameDoesNotThrow) {
	// Metals unknown to AD4 are not exceptional, so the lookup returns the
	// sentinel rather than raising. Parsing relies on that: a receptor
	// containing an exotic element must not abort the run.
	EXPECT_EQ(string_to_ad_type("Unobtainium"), AD_TYPE_SIZE);
	EXPECT_EQ(string_to_ad_type(""), AD_TYPE_SIZE);
}

}  // namespace
