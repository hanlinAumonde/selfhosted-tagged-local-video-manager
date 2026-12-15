import { of } from "rxjs";
import { toArray } from "rxjs/operators";

import { SearchField } from "@core/graphql/generated/graphql";
import { filterValidInput } from "./suggestion-input-filter";

/** Builds a string of `length` repeated characters. */
function chars(length: number): string {
    return "a".repeat(length);
}

/** Collects everything an operator lets through for a single emitted value. */
function emissionsThrough(
    operator: ReturnType<typeof filterValidInput>,
    value: string | null,
): (string | null)[] {
    let received: (string | null)[] = [];
    of(value).pipe(operator, toArray()).subscribe(values => (received = values));
    return received;
}

describe("filterValidInput", () => {
    it("lets a null value through", () => {
        // Given the operator configured for the name field
        const operator = filterValidInput(SearchField.Name);
        // When a null value is emitted
        const received = emissionsThrough(operator, null);
        // Then it reaches the subscriber, because clearing the input is a meaningful event
        expect(received).toEqual([null]);
    });

    it("lets a name at 200 characters through", () => {
        // Given the operator configured for the name field
        const operator = filterValidInput(SearchField.Name);
        // When a 200-character value is emitted
        const received = emissionsThrough(operator, chars(200));
        // Then it reaches the subscriber
        expect(received).toEqual([chars(200)]);
    });

    it("blocks a name over 200 characters", () => {
        // Given the operator configured for the name field
        const operator = filterValidInput(SearchField.Name);
        // When a 201-character value is emitted
        const received = emissionsThrough(operator, chars(201));
        // Then nothing reaches the subscriber, so no suggestion query is issued for input that cannot be valid
        expect(received).toEqual([]);
    });

    it("blocks an author over 50 characters", () => {
        // Given the operator configured for the author field
        const operator = filterValidInput(SearchField.Author);
        // When a 51-character value is emitted
        const received = emissionsThrough(operator, chars(51));
        // Then nothing reaches the subscriber
        expect(received).toEqual([]);
    });

    it("blocks a tag over 30 characters", () => {
        // Given the operator configured for the tag field
        const operator = filterValidInput(SearchField.Tag);
        // When a 31-character value is emitted
        const received = emissionsThrough(operator, chars(31));
        // Then nothing reaches the subscriber
        expect(received).toEqual([]);
    });

    it("blocks a value for an unrecognised field", () => {
        // Given the operator configured with a field outside the SearchField enum
        const operator = filterValidInput("Unknown" as SearchField);
        // When any non-empty value is emitted
        const received = emissionsThrough(operator, "anything");
        // Then nothing reaches the subscriber, because the defensive default rejects unknown fields
        expect(received).toEqual([]);
    });
});
