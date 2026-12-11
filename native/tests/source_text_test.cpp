#include <gtest/gtest.h>

#include "codechunker/source_text.hpp"

using codechunker::SourceText;

TEST(SourceText, SplitsLinesAndDropsCarriageReturns) {
    const SourceText text("a\r\nbb\r\n\r\nccc");
    ASSERT_EQ(text.line_count(), 4u);
    EXPECT_EQ(text.line(0), "a");
    EXPECT_EQ(text.line(1), "bb");
    EXPECT_EQ(text.line(2), "");
    EXPECT_EQ(text.line(3), "ccc");
}

TEST(SourceText, SizeCountsOneNewlinePerLine) {
    const SourceText text("a\nbb\nccc");
    EXPECT_EQ(text.size(0, 0), 2u);
    EXPECT_EQ(text.size(0, 2), 9u);
    EXPECT_EQ(text.size(1, 2), 7u);
}

TEST(SourceText, TextJoinsLinesWithoutTrailingNewline) {
    const SourceText text("one\ntwo\nthree\n");
    EXPECT_EQ(text.text(0, 1), "one\ntwo");
    EXPECT_EQ(text.text(2, 2), "three");
}

TEST(SourceText, BlankAndContentDetection) {
    const SourceText text("  \t\n}\n  x\n");
    EXPECT_TRUE(text.is_blank(0));
    EXPECT_FALSE(text.is_blank(1));
    EXPECT_FALSE(text.has_content(0, 1));
    EXPECT_TRUE(text.has_content(0, 2));
}

TEST(SourceText, StartsLineOnlyAfterWhitespace) {
    const SourceText text("    // note\nx = 1  // trailing");
    EXPECT_TRUE(text.starts_line(0, 4));
    EXPECT_FALSE(text.starts_line(1, 7));
}
