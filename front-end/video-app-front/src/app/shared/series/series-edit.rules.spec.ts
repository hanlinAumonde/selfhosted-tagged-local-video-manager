import { signal } from "@angular/core";
import { TestBed } from "@angular/core/testing";
import { form, ValidationError } from "@angular/forms/signals";

import { SeriesEdit } from "./series-edit.model";
import { seriesEditSchema } from "./series-edit.rules";

/** Builds a string of `length` repeated characters. */
function chars(length: number): string {
    return "a".repeat(length);
}

/** The error kinds a rule reported, in the order the rule produced them. */
function errorKinds(errors: readonly ValidationError[]): string[] {
    return errors.map(error => error.kind);
}

/** Builds a series edit form on the shared schema, ready to be inspected field by field. */
function seriesForm(initial: Partial<SeriesEdit> = {}) {
    const model = signal<SeriesEdit>({
        modify: false,
        action: "set",
        name: "",
        members: [],
        ...initial,
    });
    const field = TestBed.runInInjectionContext(() => form(model, seriesEditSchema));
    return { model, field };
}

describe("seriesEditSchema", () => {
    it("caps the series name at 100 characters", () => {
        // Given a series edit the user has opted into
        const { field } = seriesForm({ modify: true, name: chars(101) });
        // When the name is one character over the limit
        // Then it reports maxLength
        expect(errorKinds(field.name().errors())).toEqual(["maxLength"]);
    });

    it("accepts a series name at exactly 100 characters", () => {
        // Given a series edit the user has opted into
        const { field } = seriesForm({ modify: true, name: chars(100) });
        // When the name is exactly at the limit
        // Then it reports no error
        expect(field.name().errors()).toEqual([]);
    });

    /*
      `modify` off means the panel leaves the series fields alone entirely, so a stale
      over-long name must not be able to block the rest of the form from saving.
    */
    it("ignores the name while the user has not opted in", () => {
        // Given an over-long name but `modify` left off
        const { field } = seriesForm({ modify: false, name: chars(101) });
        // When the form is judged
        // Then the name is disabled and contributes nothing
        expect(field.name().disabled()).toBe(true);
        expect(field().valid()).toBe(true);
    });

    it("ignores the name when the action is to clear the series", () => {
        // Given an over-long name while clearing
        const { field } = seriesForm({ modify: true, action: "clear", name: chars(101) });
        // When the form is judged
        // Then the name is disabled, because clearing does not use it
        expect(field.name().disabled()).toBe(true);
        expect(field().valid()).toBe(true);
    });

    it("validates the name once the user opts in and assigns", () => {
        // Given an over-long name with modify on and the action set to assign
        const { field } = seriesForm({ modify: true, action: "set", name: chars(101) });
        // When the form is judged
        // Then the name is live and the form is invalid
        expect(field.name().disabled()).toBe(false);
        expect(field().valid()).toBe(false);
    });

    it("hides the member ordering unless assigning a name", () => {
        // Given a series edit that is clearing rather than assigning
        const { field } = seriesForm({ modify: true, action: "clear" });
        // When the members field is inspected
        // Then it is hidden, so no ordering is collected for an operation that discards it
        expect(field.members().hidden()).toBe(true);
    });

    it("shows the member ordering while assigning", () => {
        // Given a series edit that is assigning a name
        const { field } = seriesForm({ modify: true, action: "set" });
        // When the members field is inspected
        // Then it is visible
        expect(field.members().hidden()).toBe(false);
    });
});
