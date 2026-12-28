// Vynax unit tests: quaternions.
//
// Rotations are where a refactor goes wrong quietly. A sign error or a
// transposed axis does not crash, it produces poses that are plausible and
// wrong, and the only signal is a benchmark three hours later.
//
// random_orientation is deliberately untested here beyond its invariants:
// it draws from the RNG, and asserting values drawn from it would pin the
// order of RNG consumption into a unit test, where a legitimate change to an
// unrelated part of the search would break it for the wrong reason. The
// order of RNG consumption is the regression suite's job (#14).

#include <gtest/gtest.h>

#include "quaternion.h"

namespace {

TEST(Quaternion, IdentityIsNoRotation) {
	const qt identity = qt_identity;

	EXPECT_DOUBLE_EQ(identity.R_component_1(), 1.0);
	EXPECT_EQ(identity.R_component_2(), 0.0);
	EXPECT_EQ(identity.R_component_3(), 0.0);
	EXPECT_EQ(identity.R_component_4(), 0.0);
	EXPECT_TRUE(quaternion_is_normalized(identity));
}

TEST(Quaternion, AngleToQuaternionExactValues) {
	const qt q = angle_to_quaternion(vec(0, 0, 1), 1.0);

	EXPECT_DOUBLE_EQ(q.R_component_1(), 0.87758256189037276);
	EXPECT_EQ(q.R_component_2(), 0.0);
	EXPECT_EQ(q.R_component_3(), 0.0);
	EXPECT_DOUBLE_EQ(q.R_component_4(), 0.47942553860420301);
}

TEST(Quaternion, AngleToQuaternionProducesUnitQuaternions) {
	const vec axes[] = {vec(1, 0, 0), vec(0, 1, 0), vec(0, 0, 1)};

	for (const vec& axis : axes) {
		for (const fl angle : {0.0, 0.5, 1.0, 2.0, 3.0}) {
			const qt q = angle_to_quaternion(axis, angle);
			EXPECT_NEAR(quaternion_norm_sqr(q), 1.0, 1e-12);
			EXPECT_TRUE(quaternion_is_normalized(q));
		}
	}
}

TEST(Quaternion, AngleRoundTrips) {
	const vec rotation(0, 0, 1);
	const qt q = angle_to_quaternion(rotation, 1.0);
	const vec back = quaternion_to_angle(q);

	// quaternion_to_angle returns angle * axis
	EXPECT_NEAR(back[0], 0.0, 1e-12);
	EXPECT_NEAR(back[1], 0.0, 1e-12);
	EXPECT_NEAR(back[2], 1.0, 1e-12);
}

TEST(Quaternion, ZeroRotationIsTheIdentity) {
	const qt q = angle_to_quaternion(vec(0, 0, 0));

	EXPECT_DOUBLE_EQ(q.R_component_1(), 1.0);
	EXPECT_TRUE(quaternion_is_normalized(q));
}

TEST(Quaternion, NormalizeMakesANonUnitQuaternionUnit) {
	qt q(2.0, 0.0, 0.0, 0.0);
	EXPECT_FALSE(quaternion_is_normalized(q));

	quaternion_normalize(q);

	EXPECT_NEAR(quaternion_norm_sqr(q), 1.0, 1e-12);
	EXPECT_TRUE(quaternion_is_normalized(q));
	EXPECT_DOUBLE_EQ(q.R_component_1(), 1.0);
}

TEST(Quaternion, NormalizeApproxLeavesANearUnitQuaternionAlone) {
	// The approximate form skips the square root when the quaternion is
	// already close enough. That shortcut is on the hot path, so it is worth
	// asserting that it really does leave the value untouched rather than
	// nudging it — a nudge would accumulate over a search.
	qt q = angle_to_quaternion(vec(0, 0, 1), 1.0);
	const qt before = q;

	quaternion_normalize_approx(q);

	EXPECT_EQ(q.R_component_1(), before.R_component_1());
	EXPECT_EQ(q.R_component_4(), before.R_component_4());
}

TEST(Quaternion, DifferenceOfAQuaternionWithItselfIsZero) {
	const qt q = angle_to_quaternion(vec(0, 1, 0), 0.7);
	const vec d = quaternion_difference(q, q);

	EXPECT_NEAR(d[0], 0.0, 1e-12);
	EXPECT_NEAR(d[1], 0.0, 1e-12);
	EXPECT_NEAR(d[2], 0.0, 1e-12);
}

TEST(Quaternion, EqIsElementwise) {
	const qt a = angle_to_quaternion(vec(0, 0, 1), 1.0);
	const qt b = angle_to_quaternion(vec(0, 0, 1), 1.0);

	EXPECT_TRUE(eq(a, b));
	EXPECT_FALSE(eq(a, angle_to_quaternion(vec(0, 0, 1), 2.0)));
}

}  // namespace
