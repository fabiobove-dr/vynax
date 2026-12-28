// Vynax unit tests: triangular matrix indexing.
//
// The engine stores pairwise data in packed triangular matrices. An off-by-one
// in the index arithmetic does not crash — it silently reads the energy of a
// different atom pair, which is exactly the failure this project cannot
// afford to discover from a benchmark.

#include <gtest/gtest.h>

#include "matrix.h"

namespace {

TEST(TriangularMatrixIndex, ExactValuesForDimensionFive) {
	// Column-major packing of the upper triangle.
	EXPECT_EQ(triangular_matrix_index(5, 0, 0), 0u);
	EXPECT_EQ(triangular_matrix_index(5, 0, 1), 1u);
	EXPECT_EQ(triangular_matrix_index(5, 1, 1), 2u);
	EXPECT_EQ(triangular_matrix_index(5, 0, 2), 3u);
	EXPECT_EQ(triangular_matrix_index(5, 1, 2), 4u);
	EXPECT_EQ(triangular_matrix_index(5, 2, 2), 5u);
	EXPECT_EQ(triangular_matrix_index(5, 0, 3), 6u);
	EXPECT_EQ(triangular_matrix_index(5, 3, 3), 9u);
	EXPECT_EQ(triangular_matrix_index(5, 0, 4), 10u);
	EXPECT_EQ(triangular_matrix_index(5, 4, 4), 14u);
}

TEST(TriangularMatrixIndex, IsABijectionOntoZeroToN) {
	// n(n+1)/2 pairs must map onto exactly 0 .. n(n+1)/2 - 1, with no gaps and
	// no collisions. A single duplicated index means two atom pairs share one
	// slot and one of them is silently wrong.
	for (sz dim = 1; dim <= 12; ++dim) {
		const sz expected = dim * (dim + 1) / 2;
		std::vector<bool> seen(expected, false);

		for (sz i = 0; i < dim; ++i) {
			for (sz j = i; j < dim; ++j) {
				const sz k = triangular_matrix_index(dim, i, j);
				ASSERT_LT(k, expected) << "dim = " << dim << " (" << i << "," << j << ")";
				EXPECT_FALSE(seen[k]) << "collision at dim = " << dim
				                      << " (" << i << "," << j << ") -> " << k;
				seen[k] = true;
			}
		}

		for (sz k = 0; k < expected; ++k) {
			EXPECT_TRUE(seen[k]) << "gap at dim = " << dim << " index " << k;
		}
	}
}

TEST(TriangularMatrix, StoresAndRetrievesByPair) {
	triangular_matrix<int> m(4, 0);

	m(0, 0) = 10;
	m(0, 3) = 13;
	m(2, 2) = 22;
	m(3, 3) = 33;

	EXPECT_EQ(m(0, 0), 10);
	EXPECT_EQ(m(0, 3), 13);
	EXPECT_EQ(m(2, 2), 22);
	EXPECT_EQ(m(3, 3), 33);
	EXPECT_EQ(m(1, 1), 0);  // untouched, still the fill value
}

TEST(TriangularMatrix, PermissiveIndexIgnoresPairOrder) {
	triangular_matrix<int> m(4, 0);

	EXPECT_EQ(m.index_permissive(1, 3), m.index_permissive(3, 1));
	EXPECT_EQ(m.index_permissive(0, 2), m.index(0, 2));
}

TEST(TriangularMatrix, HasTheExpectedSize) {
	for (sz dim = 1; dim <= 8; ++dim) {
		triangular_matrix<int> m(dim, 0);
		EXPECT_EQ(m.dim(), dim);
	}
}

}  // namespace
