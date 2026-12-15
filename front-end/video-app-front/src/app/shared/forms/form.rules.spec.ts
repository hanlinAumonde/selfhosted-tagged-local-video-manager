import { signal } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { form, SchemaPath, ValidationError } from "@angular/forms/signals";

import { maxLengthRule } from "./form.rules";

/** Builds a string of `length` repeated characters. */
function chars(length: number): string {
    return "a".repeat(length);
}

/** Runs a schema rule against a single string field and returns the errors it reports. */
function stringRuleErrors(
    rule: (path: SchemaPath<string>) => void,
    value: string,
): readonly ValidationError[] {
    const model = signal(value);
    const field = TestBed.runInInjectionContext(() => form(model, path => rule(path)));
    return field().errors();
}

/** The error kinds a rule reported, in the order the rule produced them. */
function errorKinds(errors: readonly ValidationError[]): string[] {
    return errors.map(error => error.kind);
}

describe("maxLengthRule", () => {
    it("accepts a value exactly at the limit", () => {
        // Given the rule bound to a field with a limit of 10
        // When the field holds exactly 10 characters
        const errors = stringRuleErrors(path => maxLengthRule(path, 10), chars(10));
        // Then it reports no error, because the limit is inclusive
        expect(errors).toEqual([]);
    });

    it("rejects a value one character over the limit", () => {
        // Given the rule bound to a field with a limit of 10
        // When the field holds 11 characters
        const errors = stringRuleErrors(path => maxLengthRule(path, 10), chars(11));
        // Then it reports a single `maxLength` error
        expect(errorKinds(errors)).toEqual(["maxLength"]);
    });

    it("carries a message naming the limit", () => {
        // Given the rule bound to a field with a limit of 10
        // When the field holds 11 characters
        const errors = stringRuleErrors(path => maxLengthRule(path, 10), chars(11));
        // Then the message names the limit, so the template no longer has to build the text
        expect(errors[0].message).toBe("Maximum length is 10 characters");
    });

    it("measures length after trimming surrounding whitespace", () => {
        // Given the rule bound to a field with a limit of 10
        // When the field holds 10 characters padded with spaces
        const errors = stringRuleErrors(path => maxLengthRule(path, 10), `   ${chars(10)}   `);
        // Then it reports no error: unlike the built-in maxLength, this rule trims first
        expect(errors).toEqual([]);
    });

    it("accepts an empty value", () => {
        // Given the rule bound to a field with a limit of 10
        // When the field is empty
        const errors = stringRuleErrors(path => maxLengthRule(path, 10), "");
        // Then it reports no error, leaving emptiness to a `required` rule
        expect(errors).toEqual([]);
    });
});
