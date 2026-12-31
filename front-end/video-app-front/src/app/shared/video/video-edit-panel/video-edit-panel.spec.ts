import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { HarnessLoader } from '@angular/cdk/testing';
import { MatAutocompleteHarness } from '@angular/material/autocomplete/testing';
import { MatButtonHarness } from '@angular/material/button/testing';
import { MatRadioButtonHarness } from '@angular/material/radio/testing';
import { MatSlideToggleHarness } from '@angular/material/slide-toggle/testing';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';
import { MockInstance } from 'vitest';

import { VideoEditPanel } from './video-edit-panel';
import { ToastType } from '@core/toast/toast.model';
import { ToastService } from '@core/toast/toast.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import {
  GetSeriesVideosDocument,
  GetSuggestionsDocument,
  SearchSeriesByPrefixDocument,
  UpdateVideoMetadataDocument,
} from '@core/graphql/generated/graphql';
import { aBrowseNode } from '@testing/video-fixtures';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { EditableVideo, VideoEditPanelData } from '../video.model';

/** Apollo hands results to subscribers asynchronously. */
const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));
/** The series name field waits this long after typing before it asks for suggestions. */
const SUGGESTION_DEBOUNCE = 300;
/** The author and tag fields wait this long after typing before they ask for suggestions. */
const FIELD_SUGGESTION_DEBOUNCE = 500;

const aVideo = (overrides: Parameters<typeof aBrowseNode>[0] = {}): EditableVideo =>
  aBrowseNode({ id: 'v1', name: 'Trip', author: 'bob', ...overrides }).node;
const withTags = (...names: string[]) => names.map(name => ({ __typename: 'VideoTag' as const, name }));
const member = (id: string, seriesOrder: number) =>
  ({ __typename: 'Video', id, name: id, seriesOrder, thumbnail: null, duration: 60, isLocked: false });
const inSaga = () => aVideo({ seriesName: 'Saga', seriesOrder: 2 });

describe('VideoEditPanel', () => {
  let fixture: ComponentFixture<VideoEditPanel>;
  let loader: HarnessLoader;
  let apollo: ApolloTestingController;
  let close: ReturnType<typeof vi.fn>;
  let toast: MockInstance<ToastService['emitNewToast']>;
  let announced: MockInstance<VideoUpdateEventService['emitUpdated']>;

  async function openPanel(data: VideoEditPanelData) {
    close = vi.fn();
    TestBed.configureTestingModule({
      imports: [VideoEditPanel, ApolloTestingModule],
      providers: [
        { provide: MatDialogRef, useValue: { close } },
        { provide: MAT_DIALOG_DATA, useValue: data },
      ],
    });
    apollo = apolloAsInTheApp();
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
    announced = vi.spyOn(TestBed.inject(VideoUpdateEventService), 'emitUpdated').mockImplementation(() => {});

    fixture = TestBed.createComponent(VideoEditPanel);
    loader = TestbedHarnessEnvironment.loader(fixture);
    await settle();
  }

  const editVideo = (video: EditableVideo) => openPanel({ video });

  async function settle() {
    await tick();
    await fixture.whenStable();
  }

  // ─── Page reading and interaction ──────────────────────────────────

  const element = () => fixture.nativeElement as HTMLElement;
  const text = () => element().textContent!.replace(/\s+/g, ' ');
  const field = (placeholder: string) =>
    element().querySelector<HTMLInputElement>(`[placeholder="${placeholder}"]`);
  // The tag field shares the author field's placeholder.
  const authorField = () => [...element().querySelectorAll<HTMLInputElement>('input[placeholder="search"]')]
    .find(input => !input.closest('app-tag-chip-input'))!;
  const tagField = () => element().querySelector<HTMLInputElement>('app-tag-chip-input input')!;

  async function typeInto(input: HTMLInputElement | HTMLTextAreaElement, value: string) {
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await settle();
  }

  /** Types a tag and lets its suggestions arrive, none matching, which is when Enter is taken. */
  async function typeTag(tag: string) {
    await typeInto(tagField(), tag);
    await tick(FIELD_SUGGESTION_DEBOUNCE + 50);
    apollo.match(op => op.query === GetSuggestionsDocument && op.variables['input'].keyword.keyWord === tag)
      .forEach(op => op.flushData({ getSuggestions: [] }));
    await settle();
  }

  async function addTag(tag: string) {
    await typeTag(tag);
    tagField().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await settle();
  }

  const chips = () => [...element().querySelectorAll('mat-chip')].map(chip => chip.textContent!.replace('cancel', '').trim());

  const button = (label: RegExp) => loader.getHarness(MatButtonHarness.with({ text: label }));
  const SAVE = /^(Save|Saving\.\.\.)$/;
  const isEnabled = async (label: RegExp) => !(await (await button(label)).isDisabled());

  async function press(label: RegExp) {
    await (await button(label)).click();
    await settle();
  }

  async function toggleModifySeries() {
    await (await loader.getHarness(MatSlideToggleHarness.with({ label: /Modify series/ }))).toggle();
    await settle();
  }

  const seriesNameField = () => field('Search or type a new series name') as HTMLInputElement;
  const listed = () =>
    [...element().querySelectorAll('app-series-reorder-list li')].map(li => li.querySelector('span.flex-1')!.textContent!.trim());
  const movable = () =>
    [...element().querySelectorAll('app-series-reorder-list li')]
      .filter(li => [...li.querySelectorAll('button')].some(b => !b.disabled))
      .map(li => li.querySelector('span.flex-1')!.textContent!.trim());

  async function moveCurrentVideoUp() {
    const row = [...element().querySelectorAll('app-series-reorder-list li')]
      .find(li => li.textContent!.includes('Current Video'))!;
    row.querySelector<HTMLButtonElement>('button[aria-label="Move up"]')!.click();
    await settle();
  }

  // ─── Backend answers ───────────────────────────────────────────────

  async function answerMembers(series: string, ...members: ReturnType<typeof member>[]) {
    const [op, ...others] = apollo.match(GetSeriesVideosDocument).filter(op => op.operation.variables['name'] === series);
    expect(others).toHaveLength(0);
    op.flushData({ getSeriesVideos: members });
    await settle();
  }

  async function pickSeriesSuggestion(typed: string, suggestion: string) {
    const autocomplete = await loader.getHarness(MatAutocompleteHarness.with({ ancestor: 'app-series-name-input' }));
    await autocomplete.enterText(typed);
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.match(SearchSeriesByPrefixDocument)
      .filter(op => op.operation.variables['prefix'] === typed)
      .forEach(op => op.flushData({ searchSeriesByPrefix: [suggestion] }));
    await settle();
    await autocomplete.selectOption({ text: suggestion });
    await settle();
  }

  /** Saves and returns the update that was sent, still waiting for its answer. */
  async function save() {
    await press(SAVE);
    return apollo.expectOne(UpdateVideoMetadataDocument);
  }

  const sentInput = async () => (await save()).operation.variables['input'];

  async function answerUpdate(op: Awaited<ReturnType<typeof save>>, success: boolean) {
    const video = success
      ? { __typename: 'Video', id: 'v1', name: 'Trip 2', author: 'Unknown', introduction: '', seriesName: null, seriesOrder: null, tags: [] }
      : null;
    op.flushData({ updateVideoMetadata: { __typename: 'VideoMutationResult', success, video } });
    await settle();
    return video;
  }

  // ─── Scenarios ─────────────────────────────────────────────────────

  describe('author suggestions', () => {
    /** Replaces the author and waits until its suggestions are due; returns what the field then offers. */
    async function typeAuthor(author: string) {
      const field = await loader.getHarness(MatAutocompleteHarness.with({ value: 'bob' }));
      await typeInto(authorField(), author);
      await tick(FIELD_SUGGESTION_DEBOUNCE + 50);
      await field.focus();
      return async () => Promise.all((await field.getOptions()).map(option => option.getText()));
    }

    it('says there are none while the author is empty', async () => {
      /*
        Given a video by "bob" is being edited
        When the user clears the author, 500ms pass and the author field is opened
        Then the only option says there are no author suggestions
        And nothing is shown as loading
      */
      await editVideo(aVideo());

      const offered = await typeAuthor('');

      expect(await offered()).toEqual(['No author-suggestions available']);
    });

    it('shows it is loading until the authors matching the typed text arrive', async () => {
      /*
        Given a video by "bob" is being edited
        When the user types "al" as the author and 500ms pass
        Then the only option says it is loading
        When the authors "alice" and "alan" arrive
        Then these two are suggested
      */
      await editVideo(aVideo());

      const offered = await typeAuthor('al');
      expect(await offered()).toEqual(['Loading...']);

      apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['alice', 'alan'] });
      await settle();
      expect(await offered()).toEqual(['alice', 'alan']);
    });
  });

  describe('editing a video', () => {
    it('shows the video as it is now', async () => {
      /*
        Given video "v1" titled "Trip" by "bob", introduced as "Holiday", tagged "travel", 2nd in series "Saga"
        When the panel is opened to edit it
        Then those details are filled in and it says the video is currently in "Saga" (order 2)
        And there is no loved toggle: a loved mark is the user's own, set from the player
      */
      await editVideo(aVideo({ introduction: 'Holiday', tags: withTags('travel'), seriesName: 'Saga', seriesOrder: 2 }));

      expect(text()).toContain('Edit video metadata');
      expect(field('Title-video')!.value).toBe('Trip');
      expect(authorField().value).toBe('bob');
      expect(authorField().closest('section')!.querySelector('label')!.textContent!.trim()).toBe('Author:');
      expect(field('Enter introduction')!.value).toBe('Holiday');
      expect(element().querySelector('#edit-loved')).toBeNull();
      expect(chips()).toEqual(['travel']);
      expect(text()).toContain('Currently in: Saga (order 2)');
    });

    it('saves the edited details and announces the video', async () => {
      /*
        Given the panel is editing video "v1" titled "Trip" by "bob", tagged "travel"
        When the user retitles it "Trip 2", erases the author, adds tag "beach" and saves
        Then the update for "v1" carries title "Trip 2", author "Unknown", tags "travel" and "beach", no series and no loved flag
        And "v1" is announced as updated along with no series, a success toast is shown and the panel closes with the saved video
      */
      await editVideo(aVideo({ tags: withTags('travel') }));

      await typeInto(field('Title-video')!, 'Trip 2');
      await typeInto(authorField(), '');
      await addTag('beach');
      const op = await save();

      expect(op.operation.variables['input']).toEqual({
        videoId: 'v1', name: 'Trip 2', introduction: '', tags: ['travel', 'beach'], author: 'Unknown',
      });
      const saved = await answerUpdate(op, true);
      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1'], []);
      expect(toast).toHaveBeenCalledExactlyOnceWith('Video information updated successfully.', ToastType.Success);
      expect(close).toHaveBeenCalledExactlyOnceWith({ success: true, video: saved });
    });

    it('offers to add a new tag with Enter', async () => {
      /*
        Given the panel is open for a video
        When the user types tag "zzz", and no tag matches it
        Then the tag field says Enter adds "zzz"
      */
      await editVideo(aVideo());

      await typeTag('zzz');
      const tags = await loader.getHarness(MatAutocompleteHarness.with({ ancestor: 'app-tag-chip-input' }));
      await tags.focus();
      const options = await Promise.all((await tags.getOptions()).map(option => option.getText()));
      expect(options.map(text => text.replace(/\s+/g, ' ').trim())).toEqual(['No tags to suggest Press Enter to add "zzz"']);
    });

    it('requires a title', async () => {
      /*
        Given the panel is editing video "v1"
        When the user erases the title
        Then "Save" is disabled
      */
      await editVideo(aVideo());
      expect(await isEnabled(SAVE)).toBe(true);

      await typeInto(field('Title-video')!, '');

      expect(await isEnabled(SAVE)).toBe(false);
    });

    it('stays open when the update fails', async () => {
      /*
        Given the panel is editing video "v1"
        When the user saves and the backend reports the update did not succeed
        Then an error toast is shown, nothing is announced and the panel stays open with "Save" enabled
      */
      await editVideo(aVideo());

      await answerUpdate(await save(), false);

      expect(toast).toHaveBeenCalledExactlyOnceWith('Failed to update video metadata.', ToastType.Error);
      expect(announced).not.toHaveBeenCalled();
      expect(close).not.toHaveBeenCalled();
      expect(await isEnabled(SAVE)).toBe(true);
    });
  });

  describe('changing the series', () => {
    it('moves the video within its series', async () => {
      /*
        Given video "v1" is 2nd in series "Saga" after "a" and before "c"
        When the user turns on "Modify series"
        Then the members of "Saga" are listed "a", the current video, "c", and only the current video can move
        When the user moves the current video up and saves
        Then the update sets series "Saga" with the order v1=1, a=2, c=3
        And "v1", "a" and "c" are all announced as updated, along with series "Saga" only
      */
      await editVideo(inSaga());

      await toggleModifySeries();
      await answerMembers('Saga', member('c', 3), member('v1', 2), member('a', 1));
      expect(listed()).toEqual(['a', 'Current Video', 'c']);
      expect(movable()).toEqual(['Current Video']);

      await moveCurrentVideoUp();
      const op = await save();
      expect(op.operation.variables['input'].series).toEqual({
        clear: false,
        name: 'Saga',
        orders: [{ videoId: 'v1', order: 1 }, { videoId: 'a', order: 2 }, { videoId: 'c', order: 3 }],
      });

      await answerUpdate(op, true);
      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1', 'a', 'c'], ['Saga']);
    });

    it('joins a series picked from the suggestions, at its end', async () => {
      /*
        Given video "v1" is in no series
        When the user turns on "Modify series"
        Then only the current video is listed
        When the user types "Ep" and picks the suggestion "Epic", whose members are "x" then "y"
        Then "x", "y" and the current video are listed
        When the user saves
        Then the update sets series "Epic" with the order x=1, y=2, v1=3
        And "v1", "x" and "y" are all announced as updated, along with series "Epic" only
      */
      await editVideo(aVideo());

      await toggleModifySeries();
      expect(listed()).toEqual(['Current Video']);

      await pickSeriesSuggestion('Ep', 'Epic');
      await answerMembers('Epic', member('y', 2), member('x', 1));
      expect(listed()).toEqual(['x', 'y', 'Current Video']);

      const op = await save();
      expect(op.operation.variables['input'].series).toEqual({
        clear: false,
        name: 'Epic',
        orders: [{ videoId: 'x', order: 1 }, { videoId: 'y', order: 2 }, { videoId: 'v1', order: 3 }],
      });

      await answerUpdate(op, true);
      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1', 'x', 'y'], ['Epic']);
    });

    it('announces both the series the video joins and the one it leaves', async () => {
      /*
        Given video "v1" is 2nd in series "Saga"
        When the user moves it to the suggested series "Epic", whose members are "x" then "y", and saves
        Then "v1", "x" and "y" are announced as updated, along with series "Epic" and "Saga"
      */
      await editVideo(inSaga());
      await toggleModifySeries();
      await answerMembers('Saga', member('a', 1), member('v1', 2));

      await typeInto(seriesNameField(), '');
      await pickSeriesSuggestion('Ep', 'Epic');
      await answerMembers('Epic', member('x', 1), member('y', 2));
      await answerUpdate(await save(), true);

      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1', 'x', 'y'], ['Epic', 'Saga']);
    });

    it('announces no series when only other details of a series member change', async () => {
      /*
        Given video "v1" is 2nd in series "Saga"
        When the user only retitles it "Trip 2" and saves
        Then "v1" is announced as updated, along with no series
      */
      await editVideo(inSaga());

      await typeInto(field('Title-video')!, 'Trip 2');
      await answerUpdate(await save(), true);

      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1'], []);
    });

    it('starts a new series when a name is typed rather than picked', async () => {
      /*
        Given video "v1" is 2nd in series "Saga" and its members are listed
        When the user types the series name "Fresh"
        Then only the current video is listed
        When the user saves
        Then the update sets series "Fresh" with only v1=1
      */
      await editVideo(inSaga());
      await toggleModifySeries();
      await answerMembers('Saga', member('a', 1), member('v1', 2));

      await typeInto(seriesNameField(), 'Fresh');
      expect(listed()).toEqual(['Current Video']);

      expect((await sentInput()).series).toEqual({ clear: false, name: 'Fresh', orders: [{ videoId: 'v1', order: 1 }] });
    });

    it('ignores the members of a series the user has already moved away from', async () => {
      /*
        Given video "v1" is 2nd in series "Saga"
        When the user turns on "Modify series" and types "Fresh" before the members of "Saga" arrive
        And the members of "Saga" then arrive
        Then only the current video is listed
        When the user saves
        Then the update sets series "Fresh" with only v1=1
      */
      await editVideo(inSaga());
      await toggleModifySeries();

      await typeInto(seriesNameField(), 'Fresh');
      await answerMembers('Saga', member('a', 1), member('v1', 2));
      expect(listed()).toEqual(['Current Video']);

      expect((await sentInput()).series).toEqual({ clear: false, name: 'Fresh', orders: [{ videoId: 'v1', order: 1 }] });
    });

    it('removes the video from its series', async () => {
      /*
        Given video "v1" is in series "Saga"
        When the user turns on "Modify series", chooses "Clear" and saves
        Then the update clears the series
        And "v1" is announced as updated, along with series "Saga"
      */
      await editVideo(inSaga());
      await toggleModifySeries();

      await (await loader.getHarness(MatRadioButtonHarness.with({ label: /Clear/ }))).check();
      await settle();
      expect(text()).toContain('This video will be removed from its current series on save.');

      const op = await save();
      expect(op.operation.variables['input'].series).toEqual({ clear: true });

      await answerUpdate(op, true);
      expect(announced).toHaveBeenCalledExactlyOnceWith(['v1'], ['Saga']);
    });

    it('leaves the series untouched once "Modify series" is turned off again', async () => {
      /*
        Given video "v1" is in series "Saga"
        When the user turns on "Modify series", types "Fresh" and turns it off again
        Then it says the video is currently in "Saga"
        When the user saves
        Then the update carries no series
        When the user turns on "Modify series" once more
        Then the series name is "Saga" again
      */
      await editVideo(inSaga());
      await toggleModifySeries();
      await typeInto(seriesNameField(), 'Fresh');

      await toggleModifySeries();
      expect(text()).toContain('Currently in: Saga');

      expect((await sentInput()).series).toBeUndefined();

      await toggleModifySeries();
      expect(seriesNameField().value).toBe('Saga');
    });
  });

  it('closes without saving on cancel', async () => {
    /*
      Given the panel is editing video "v1"
      When the user cancels
      Then the panel closes with nothing and no update is sent
    */
    await editVideo(aVideo());

    await press(/Cancel/);

    expect(close).toHaveBeenCalledExactlyOnceWith();
    apollo.expectNone(UpdateVideoMetadataDocument);
  });
});
