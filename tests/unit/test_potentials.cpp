// Vynax unit tests: the Vina scoring terms.
//
// Every expected value here was produced by the current implementation and
// printed with 17 significant digits, then pasted in. That is deliberate.
// These are characterisation tests: they do not assert that Vina's physics is
// right, they assert that it has not changed. A refactor that alters the last
// bit of a scoring term changes every number this project will ever publish,
// and the point of this file is that such a change cannot pass unnoticed.
//
// EXPECT_DOUBLE_EQ allows 4 ULPs. Where a term is exactly representable the
// tests use EXPECT_EQ instead, so that "exactly zero" means exactly zero.
//
// The parameters are the defaults from scoring_function.h:
//
//     vina_gaussian(0, 0.5, 8.0)        gauss1
//     vina_gaussian(3, 2.0, 8.0)        gauss2
//     vina_repulsion(0.0, 8.0)
//     vina_hydrophobic(0.5, 1.5, 8.0)
//     vina_non_dir_h_bond(-0.7, 0, 8.0)

#include <gtest/gtest.h>

#include "potentials.h"

namespace {

constexpr sz C_H = XS_TYPE_C_H;  // carbon, hydrophobic
constexpr sz O_A = XS_TYPE_O_A;  // oxygen, acceptor
constexpr sz N_D = XS_TYPE_N_D;  // nitrogen, donor

// ---------------------------------------------------------------------------
// optimal_distance and the radii it is built from
// ---------------------------------------------------------------------------

TEST(OptimalDistance, MatchesTheSumOfRadii) {
	EXPECT_DOUBLE_EQ(xs_radius(C_H), 1.9);
	EXPECT_DOUBLE_EQ(xs_radius(O_A), 1.7);
	EXPECT_DOUBLE_EQ(xs_radius(N_D), 1.8);

	EXPECT_DOUBLE_EQ(optimal_distance(C_H, C_H), 3.7999999999999998);
	EXPECT_DOUBLE_EQ(optimal_distance(C_H, O_A), 3.5999999999999996);
	EXPECT_DOUBLE_EQ(optimal_distance(N_D, O_A), 3.5);
}

TEST(OptimalDistance, IsSymmetric) {
	EXPECT_EQ(optimal_distance(C_H, O_A), optimal_distance(O_A, C_H));
	EXPECT_EQ(optimal_distance(N_D, O_A), optimal_distance(O_A, N_D));
}

// ---------------------------------------------------------------------------
// gauss1: offset 0, width 0.5
// ---------------------------------------------------------------------------

TEST(VinaGaussian1, ExactValues) {
	vina_gaussian g1(0, 0.5, 8.0);

	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, 0.5), 1.2081820198999795e-19);
	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, 1.0), 2.4017347816209693e-14);
	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, 2.0), 2.3525752000097794e-06);
	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, 3.0), 0.077304740443299838);
	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, 7.999), 2.3483991489576613e-31);
}

TEST(VinaGaussian1, PeaksAtTheOptimalDistance) {
	vina_gaussian g1(0, 0.5, 8.0);
	const fl opt = optimal_distance(C_H, C_H);

	EXPECT_DOUBLE_EQ(g1.eval(C_H, C_H, opt), 1.0);
	EXPECT_LT(g1.eval(C_H, C_H, opt - 0.1), 1.0);
	EXPECT_LT(g1.eval(C_H, C_H, opt + 0.1), 1.0);
}

// The gaussian is symmetric about the optimal distance in exact arithmetic.
// In floating point it is not quite: r = 3.6 and r = 4.0 are equidistant from
// 3.8, yet the results differ in the last bits, because `r - optimal` is not
// computed to the same rounding on both sides.
//
// The gap is about 5 ULPs — wide enough that EXPECT_DOUBLE_EQ, which allows
// 4, calls these two values different. That is worth knowing: the asymmetry is
// not down in the noise of the last bit, it is just above the threshold at
// which GoogleTest stops considering two doubles equal.
//
// This is not a defect, and the test is here so that nobody "fixes" it into
// exact symmetry — doing so would change every docking result in the project's
// history.
TEST(VinaGaussian1, IsSymmetricOnlyToWithinRounding) {
	vina_gaussian g1(0, 0.5, 8.0);

	const fl below = g1.eval(C_H, C_H, 3.6);
	const fl above = g1.eval(C_H, C_H, 4.0);

	EXPECT_DOUBLE_EQ(below, 0.85214378896621168);
	EXPECT_DOUBLE_EQ(above, 0.85214378896621112);

	EXPECT_NE(below, above);
	EXPECT_NEAR(below, above, 1e-15);
}

// ---------------------------------------------------------------------------
// gauss2: offset 3, width 2.0
// ---------------------------------------------------------------------------

TEST(VinaGaussian2, ExactValues) {
	vina_gaussian g2(3, 2.0, 8.0);

	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 0.5), 4.9058357456207724e-05);
	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 1.0), 0.00022262985691888897);
	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 2.0), 0.0031511115984444414);
	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 3.0), 0.027051846866350416);
	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 4.0), 0.14085842092104503);
}

// gauss2 is wide enough that it has not decayed by the time the cutoff
// arrives: it is still worth 0.698 at r = 7.999 and exactly 0 at r = 8.0.
//
// So the potential is discontinuous at the cutoff, by about 70% of its peak.
// That is inherited behaviour, not something Vynax introduced, and it is
// pinned here because it is exactly the kind of thing a well-meaning
// "smooth the cutoff" change would alter — which would be a scientific change
// requiring its own evidence, not a cleanup.
TEST(VinaGaussian2, IsDiscontinuousAtTheCutoff) {
	vina_gaussian g2(3, 2.0, 8.0);

	EXPECT_DOUBLE_EQ(g2.eval(C_H, C_H, 7.999), 0.69809488294978994);
	EXPECT_EQ(g2.eval(C_H, C_H, 8.0), 0.0);
	EXPECT_EQ(g2.eval(C_H, C_H, 9.0), 0.0);
}

// ---------------------------------------------------------------------------
// repulsion
// ---------------------------------------------------------------------------

TEST(VinaRepulsion, ExactValues) {
	vina_repulsion rep(0.0, 8.0);

	EXPECT_DOUBLE_EQ(rep.eval(C_H, C_H, 0.5), 10.889999999999999);
	EXPECT_DOUBLE_EQ(rep.eval(C_H, C_H, 1.0), 7.839999999999999);
	EXPECT_DOUBLE_EQ(rep.eval(C_H, C_H, 2.0), 3.2399999999999993);
	EXPECT_DOUBLE_EQ(rep.eval(C_H, C_H, 3.0), 0.63999999999999968);
	EXPECT_DOUBLE_EQ(rep.eval(C_H, C_H, 3.6), 0.039999999999999897);
}

TEST(VinaRepulsion, IsZeroAtAndBeyondTheOptimalDistance) {
	vina_repulsion rep(0.0, 8.0);
	const fl opt = optimal_distance(C_H, C_H);

	EXPECT_EQ(rep.eval(C_H, C_H, opt), 0.0);
	EXPECT_EQ(rep.eval(C_H, C_H, 4.0), 0.0);
	EXPECT_EQ(rep.eval(C_H, C_H, 7.999), 0.0);
}

TEST(VinaRepulsion, GrowsAsAtomsApproach) {
	vina_repulsion rep(0.0, 8.0);

	EXPECT_GT(rep.eval(C_H, C_H, 0.5), rep.eval(C_H, C_H, 1.0));
	EXPECT_GT(rep.eval(C_H, C_H, 1.0), rep.eval(C_H, C_H, 2.0));
	EXPECT_GT(rep.eval(C_H, C_H, 2.0), rep.eval(C_H, C_H, 3.0));
}

// ---------------------------------------------------------------------------
// hydrophobic
// ---------------------------------------------------------------------------

TEST(VinaHydrophobic, AppliesOnlyWhenBothAtomsAreHydrophobic) {
	vina_hydrophobic hyd(0.5, 1.5, 8.0);

	// carbon-carbon: both hydrophobic
	EXPECT_DOUBLE_EQ(hyd.eval(C_H, C_H, 2.0), 1.0);
	EXPECT_DOUBLE_EQ(hyd.eval(C_H, C_H, 4.0), 1.0);

	// carbon-oxygen: oxygen is not
	EXPECT_EQ(hyd.eval(C_H, O_A, 2.0), 0.0);
	EXPECT_EQ(hyd.eval(C_H, O_A, 4.0), 0.0);
}

TEST(VinaHydrophobic, IsZeroPastTheSlope) {
	vina_hydrophobic hyd(0.5, 1.5, 8.0);

	// slope_step runs from good = 0.5 to bad = 1.5 in r - optimal_distance,
	// so with optimal = 3.8 the term reaches zero at r = 5.3.
	EXPECT_DOUBLE_EQ(hyd.eval(C_H, C_H, 4.3), 1.0);
	EXPECT_EQ(hyd.eval(C_H, C_H, 5.3), 0.0);
	EXPECT_EQ(hyd.eval(C_H, C_H, 7.999), 0.0);
}

// ---------------------------------------------------------------------------
// non-directional hydrogen bond
// ---------------------------------------------------------------------------

TEST(VinaHydrogenBond, AppliesOnlyBetweenDonorAndAcceptor) {
	vina_non_dir_h_bond hb(-0.7, 0, 8.0);

	// nitrogen donor with oxygen acceptor
	EXPECT_DOUBLE_EQ(hb.eval(N_D, O_A, 2.0), 1.0);
	EXPECT_DOUBLE_EQ(hb.eval(N_D, O_A, 3.0), 0.7142857142857143);

	// two carbons: neither donates nor accepts
	EXPECT_EQ(hb.eval(C_H, C_H, 2.0), 0.0);
	EXPECT_EQ(hb.eval(C_H, C_H, 3.0), 0.0);
}

TEST(VinaHydrogenBond, IsZeroAtAndBeyondTheOptimalDistance) {
	vina_non_dir_h_bond hb(-0.7, 0, 8.0);

	EXPECT_EQ(hb.eval(N_D, O_A, 3.5), 0.0);
	EXPECT_EQ(hb.eval(N_D, O_A, 3.6), 0.0);
	EXPECT_EQ(hb.eval(N_D, O_A, 7.999), 0.0);
}

// ---------------------------------------------------------------------------
// slope_step, which several terms are built on
// ---------------------------------------------------------------------------

TEST(SlopeStep, InterpolatesBetweenGoodAndBad) {
	EXPECT_DOUBLE_EQ(slope_step(1.5, 0.5, 0.0), 1.0);
	EXPECT_DOUBLE_EQ(slope_step(1.5, 0.5, 0.5), 1.0);
	EXPECT_DOUBLE_EQ(slope_step(1.5, 0.5, 1.0), 0.5);
	EXPECT_EQ(slope_step(1.5, 0.5, 1.5), 0.0);
	EXPECT_EQ(slope_step(1.5, 0.5, 2.0), 0.0);
}

// ---------------------------------------------------------------------------
// properties that hold across every term
// ---------------------------------------------------------------------------

TEST(AllVinaTerms, ReturnZeroAtAndBeyondTheCutoff) {
	vina_gaussian g1(0, 0.5, 8.0);
	vina_gaussian g2(3, 2.0, 8.0);
	vina_repulsion rep(0.0, 8.0);
	vina_hydrophobic hyd(0.5, 1.5, 8.0);
	vina_non_dir_h_bond hb(-0.7, 0, 8.0);

	for (const fl r : {8.0, 8.5, 10.0, 100.0}) {
		EXPECT_EQ(g1.eval(C_H, C_H, r), 0.0) << "gauss1 at r = " << r;
		EXPECT_EQ(g2.eval(C_H, C_H, r), 0.0) << "gauss2 at r = " << r;
		EXPECT_EQ(rep.eval(C_H, C_H, r), 0.0) << "repulsion at r = " << r;
		EXPECT_EQ(hyd.eval(C_H, C_H, r), 0.0) << "hydrophobic at r = " << r;
		EXPECT_EQ(hb.eval(N_D, O_A, r), 0.0) << "h-bond at r = " << r;
	}
}

TEST(AllVinaTerms, ReportTheirCutoff) {
	vina_gaussian g1(0, 0.5, 8.0);
	vina_repulsion rep(0.0, 8.0);
	vina_hydrophobic hyd(0.5, 1.5, 8.0);
	vina_non_dir_h_bond hb(-0.7, 0, 8.0);

	EXPECT_DOUBLE_EQ(g1.get_cutoff(), 8.0);
	EXPECT_DOUBLE_EQ(rep.get_cutoff(), 8.0);
	EXPECT_DOUBLE_EQ(hyd.get_cutoff(), 8.0);
	EXPECT_DOUBLE_EQ(hb.get_cutoff(), 8.0);
}

TEST(AllVinaTerms, AreSymmetricInTheirAtomTypes) {
	vina_gaussian g1(0, 0.5, 8.0);
	vina_repulsion rep(0.0, 8.0);
	vina_hydrophobic hyd(0.5, 1.5, 8.0);
	vina_non_dir_h_bond hb(-0.7, 0, 8.0);

	for (const fl r : {1.0, 2.0, 3.0, 4.0, 5.0}) {
		EXPECT_EQ(g1.eval(C_H, O_A, r), g1.eval(O_A, C_H, r)) << "r = " << r;
		EXPECT_EQ(rep.eval(C_H, O_A, r), rep.eval(O_A, C_H, r)) << "r = " << r;
		EXPECT_EQ(hyd.eval(C_H, O_A, r), hyd.eval(O_A, C_H, r)) << "r = " << r;
		EXPECT_EQ(hb.eval(N_D, O_A, r), hb.eval(O_A, N_D, r)) << "r = " << r;
	}
}

}  // namespace
