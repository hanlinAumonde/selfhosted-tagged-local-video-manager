import { signal } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { form, ValidationError } from "@angular/forms/signals";

import { tagListRule, validateTag, validateTagsArray } from "./tag.rules";

/** Builds a string of `length` repeated characters. */
function chars(length: number): string {
    return "a".repeat(length);
}

/** Runs a schema rule against a single string-array field and returns the errors it reports. */
function tagListRuleErrors(tags: string[]): readonly ValidationError[] {
    const model = signal(tags);
    const field = TestBed.runInInjectionContext(() => form(model, path => tagListRule(path)));
    return field().errors();
}

/** The error kinds a rule reported, in the order the rule produced them. */
function errorKinds(errors: readonly ValidationError[]): string[] {
    return errors.map(error => error.kind);
}

describe("validateTag", () => {
    it("accepts an empty tag", () => {
        // Given the tag rule
        // When an empty string is validated
        const result = validateTag("");
        // Then the result is valid, because emptiness is rejected elsewhere
        expect(result).toEqual({ valid: true });
    });

    it("accepts a whitespace-only tag", () => {
        // Given the tag rule
        // When a value of only spaces is validated
        const result = validateTag("   ");
        // Then the result is valid, because it trims to nothing and is treated as absent
        expect(result).toEqual({ valid: true });
    });

    it("accepts a tag exactly at 30 characters", () => {
        // Given the tag rule
        // When a 30-character tag is validated
        const result = validateTag(chars(30));
        // Then the result is valid
        expect(result).toEqual({ valid: true });
    });

    it("rejects a tag over 30 characters", () => {
        // Given the tag rule
        // When a 31-character tag is validated
        const result = validateTag(chars(31));
        // Then the result is invalid and its message names the 30-character limit
        expect(result).toEqual({ valid: false, error: "Tag maximum length is 30 characters" });
    });
});

describe("validateTagsArray", () => {
    it("accepts exactly 50 tags", () => {
        // Given the tag list rule
        // When a list of exactly 50 tags is validated
        const result = validateTagsArray(Array.from({ length: 50 }, (_, i) => `tag${i}`));
        // Then the result is valid, because the cap is inclusive
        expect(result).toEqual({ valid: true });
    });

    it("rejects 51 tags", () => {
        // Given the tag list rule
        // When a list of 51 tags is validated
        const result = validateTagsArray(Array.from({ length: 51 }, (_, i) => `tag${i}`));
        // Then the result is invalid and its message names the cap of 50
        expect(result).toEqual({ valid: false, error: "Maximum 50 tags allowed" });
    });

    it("accepts an empty list", () => {
        // Given the tag list rule
        // When an empty list is validated
        const result = validateTagsArray([]);
        // Then the result is valid
        expect(result).toEqual({ valid: true });
    });
});

describe("tagListRule", () => {
    it("accepts exactly 50 tags", () => {
        // Given the tag list rule
        // When the field holds exactly 50 tags
        const errors = tagListRuleErrors(Array.from({ length: 50 }, (_, i) => `tag${i}`));
        // Then it reports no error, because the cap is inclusive
        expect(errors).toEqual([]);
    });

    it("rejects 51 tags", () => {
        // Given the tag list rule
        // When the field holds 51 tags
        const errors = tagListRuleErrors(Array.from({ length: 51 }, (_, i) => `tag${i}`));
        // Then it reports a `maxTags` error, the rule that used to live outside the form entirely
        expect(errorKinds(errors)).toEqual(["maxTags"]);
    });

    it("carries a message naming the cap", () => {
        // Given the tag list rule
        // When the field holds 51 tags
        const errors = tagListRuleErrors(Array.from({ length: 51 }, (_, i) => `tag${i}`));
        // Then the message matches the one validateTagsArray produced
        expect(errors[0].message).toBe("Maximum 50 tags allowed");
    });

    it("accepts an empty list", () => {
        // Given the tag list rule
        // When the field holds no tags
        const errors = tagListRuleErrors([]);
        // Then it reports no error
        expect(errors).toEqual([]);
    });
});
