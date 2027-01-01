import { signal } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { form, SchemaPath, ValidationError } from "@angular/forms/signals";

import { folderNameRule } from "./folder-name.rules";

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

describe("folderNameRule", () => {
    it("rejects an empty name as required", () => {
        // Given the folder name rule
        // When the field is empty
        const errors = stringRuleErrors(folderNameRule, "");
        // Then it reports `required`
        expect(errorKinds(errors)).toEqual(["required"]);
    });

    it("rejects a whitespace-only name as required", () => {
        // Given the folder name rule
        // When the field holds only spaces
        const errors = stringRuleErrors(folderNameRule, "    ");
        // Then it reports `required`, because the value is trimmed before being judged
        expect(errorKinds(errors)).toEqual(["required"]);
    });

    it("rejects a name containing a forward slash", () => {
        // Given the folder name rule
        // When the field holds "season/1"
        const errors = stringRuleErrors(folderNameRule, "season/1");
        // Then it reports `folderSeparator`
        expect(errorKinds(errors)).toEqual(["folderSeparator"]);
    });

    it("rejects a name containing a backslash", () => {
        // Given the folder name rule
        // When the field holds "season\\1"
        const errors = stringRuleErrors(folderNameRule, "season\\1");
        // Then it reports `folderSeparator`
        expect(errorKinds(errors)).toEqual(["folderSeparator"]);
    });

    it("rejects a single dot", () => {
        // Given the folder name rule
        // When the field holds "."
        const errors = stringRuleErrors(folderNameRule, ".");
        // Then it reports `folderRelativeReference`
        expect(errorKinds(errors)).toEqual(["folderRelativeReference"]);
    });

    it("rejects a double dot", () => {
        // Given the folder name rule
        // When the field holds ".."
        const errors = stringRuleErrors(folderNameRule, "..");
        // Then it reports `folderRelativeReference`
        expect(errorKinds(errors)).toEqual(["folderRelativeReference"]);
    });

    it("accepts a name that merely starts with a dot", () => {
        // Given the folder name rule
        // When the field holds ".hidden"
        const errors = stringRuleErrors(folderNameRule, ".hidden");
        // Then it reports no error
        expect(errors).toEqual([]);
    });

    it("rejects a name over 200 characters", () => {
        // Given the folder name rule
        // When the field holds 201 characters
        const errors = stringRuleErrors(folderNameRule, chars(201));
        // Then it reports `maxLength`
        expect(errorKinds(errors)).toEqual(["maxLength"]);
    });

    it("reports the separator error in preference to the length error", () => {
        // Given the folder name rule
        // When the field holds a 201-character name that also contains "/"
        const errors = stringRuleErrors(folderNameRule, `${chars(200)}/`);
        // Then it reports only `folderSeparator`: the checks stop at the first failure
        expect(errorKinds(errors)).toEqual(["folderSeparator"]);
    });

    it.each(["@eaDir", "SYSTEM VOLUME INFORMATION", " lost+found "])(
        "rejects %s, which the system reserves",
        name => {
            // Given the folder name rule
            // When the field holds a system folder's name, in any letter case and padding
            const errors = stringRuleErrors(folderNameRule, name);
            // Then it reports `folderReserved`
            expect(errorKinds(errors)).toEqual(["folderReserved"]);
        },
    );

    it("accepts an ordinary folder name", () => {
        // Given the folder name rule
        // When the field holds "Season 1"
        const errors = stringRuleErrors(folderNameRule, "Season 1");
        // Then it reports no error
        expect(errors).toEqual([]);
    });

    /*
      The messages moved out of NewFolderPanel's errorMessage() and into the rule. They are
      asserted verbatim so centralising them cannot quietly reword what the user reads.
    */
    it("keeps the wording the panel used for a missing name", () => {
        // Given the folder name rule
        // When the field is empty
        const errors = stringRuleErrors(folderNameRule, "");
        // Then the message is the one the panel used to build
        expect(errors[0].message).toBe("A folder name is required");
    });

    it("keeps the wording the panel used for a separator", () => {
        // Given the folder name rule
        // When the field holds "season/1"
        const errors = stringRuleErrors(folderNameRule, "season/1");
        // Then the message is the one the panel used to build
        expect(errors[0].message).toBe('A folder name cannot contain "/" or "\\"');
    });

    it("keeps the wording the panel used for a relative reference", () => {
        // Given the folder name rule
        // When the field holds ".."
        const errors = stringRuleErrors(folderNameRule, "..");
        // Then the message is the one the panel used to build
        expect(errors[0].message).toBe("That is not a folder name");
    });

    it("keeps the wording the panel used for an over-long name", () => {
        // Given the folder name rule
        // When the field holds 201 characters
        const errors = stringRuleErrors(folderNameRule, chars(201));
        // Then the message is the one the panel used to build
        expect(errors[0].message).toBe("Maximum length is 200 characters");
    });
});
