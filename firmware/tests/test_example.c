/* Example host test: shows the structure of a test file. Replace it with the first real test of a module. */
#include "unity.h"

void setUp(void) {}
void tearDown(void) {}

static void test_unity_runs(void)
{
    TEST_ASSERT_EQUAL_INT(4, 2 + 2);
}

int main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_unity_runs);
    return UNITY_END();
}
