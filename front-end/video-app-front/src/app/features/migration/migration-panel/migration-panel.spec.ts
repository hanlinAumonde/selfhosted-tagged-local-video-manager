import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { HarnessLoader } from '@angular/cdk/testing';
import { MatButtonHarness } from '@angular/material/button/testing';
import { MatRadioButtonHarness } from '@angular/material/radio/testing';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { ApolloTestingController, ApolloTestingModule, TestOperation } from 'apollo-angular/testing';
import { MockInstance } from 'vitest';

import { MigrationPanel } from './migration-panel';
import { ToastType } from '@core/toast/toast.model';
import { ToastService } from '@core/toast/toast.service';
import { MigrationTrackerService } from '../migration-tracker.service';
import {
  BrowseDirectoryDocument,
  CreateDirectoryDocument,
  CreateMigrationDocument,
  ListSubdirectoriesDocument,
  MigrationPreflightDocument,
} from '@core/graphql/generated/graphql';
import { aMigrationTask } from '@testing/migration-fixtures';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { MigrationPanelData, MigrationSourceVideo } from '../migration.model';

/** Apollo hands results to subscribers asynchronously. */
const tick = () => new Promise<void>(resolve => setTimeout(resolve));

const video = (id: string, name = `${id}.mp4`): MigrationSourceVideo => ({ id, name, size: 1000 });

const fileItem = (sourceVideoId: string, overrides: Record<string, unknown> = {}) => ({
  __typename: 'MigrationPreflightItem',
  sourceVideoId,
  result: {
    __typename: 'MigrationFilePreflight',
    valid: true,
    sourceFileSize: '1000',
    conflictExists: false,
    alreadyMigrating: false,
    sameLocation: false,
    errorMessage: null,
    ...overrides,
  },
});

const ready = (id: string) => fileItem(id);
const conflicting = (id: string) => fileItem(id, { conflictExists: true });
const alreadyThere = (id: string) =>
  fileItem(id, { valid: false, sameLocation: true, errorMessage: 'source path and target path are the same' });
const alreadyMigrating = (id: string) =>
  fileItem(id, { valid: false, alreadyMigrating: true, errorMessage: 'the file already has an active migration task' });

describe('MigrationPanel', () => {
  let fixture: ComponentFixture<MigrationPanel>;
  let loader: HarnessLoader;
  let apollo: ApolloTestingController;
  let close: ReturnType<typeof vi.fn>;
  let toast: MockInstance<ToastService['emitNewToast']>;
  let trackMigration: MockInstance<MigrationTrackerService['trackMigration']>;

  async function openPanel(videos: MigrationSourceVideo[], sourceCurrentDir = 'local/src') {
    close = vi.fn();
    TestBed.configureTestingModule({
      imports: [MigrationPanel, ApolloTestingModule],
      providers: [
        { provide: MatDialogRef, useValue: { close } },
        { provide: MAT_DIALOG_DATA, useValue: { videos, sourceCurrentDir } satisfies MigrationPanelData },
      ],
    });
    apollo = apolloAsInTheApp();
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
    const tracker = TestBed.inject(MigrationTrackerService);
    trackMigration = vi.spyOn(tracker, 'trackMigration').mockImplementation(() => {});

    fixture = TestBed.createComponent(MigrationPanel);
    loader = TestbedHarnessEnvironment.loader(fixture);
    await settle();
  }

  async function settle() {
    await tick();
    await fixture.whenStable();
  }

  // ─── Page reading and interaction ──────────────────────────────────

  const element = () => fixture.nativeElement as HTMLElement;
  const text = () => element().textContent!.replace(/\s+/g, ' ');

  const folderButtons = () =>
    [...element().querySelectorAll('button')].filter(b => b.querySelector('mat-icon[fonticon="folder"]'));
  const shownFolders = () => folderButtons().map(b => b.textContent!.replace('folder', '').trim());

  const breadcrumbButtons = () =>
    [...element().querySelector('mat-icon[fonticon="home"]')!.closest('div')!.querySelectorAll('button')];
  const breadcrumb = () => breadcrumbButtons().slice(1).map(b => b.textContent!.trim());

  async function openFolder(name: string) {
    folderButtons().find(b => b.textContent!.includes(name))!.click();
    await settle();
  }

  async function typeFilter(keyword: string) {
    const input = element().querySelector<HTMLInputElement>('input[placeholder="Filter folders"]')!;
    input.value = keyword;
    input.dispatchEvent(new Event('input'));
    await settle();
  }

  const filterValue = () => element().querySelector<HTMLInputElement>('input[placeholder="Filter folders"]')!.value;

  async function toggleSort() {
    [...element().querySelectorAll('button')].find(b => b.textContent!.trim().endsWith('Name'))!.click();
    await settle();
  }

  const button = (label: string) => loader.getHarness(MatButtonHarness.with({ text: new RegExp(label) }));
  const isEnabled = async (label: string) => !(await (await button(label)).isDisabled());

  async function press(label: string) {
    await (await button(label)).click();
    await settle();
  }

  async function pickStrategy(label: 'Rename' | 'Overwrite' | 'Skip') {
    await (await loader.getHarness(MatRadioButtonHarness.with({ label: new RegExp(label) }))).check();
    await settle();
  }

  const checkedStrategy = async () => {
    for (const radio of await loader.getAllHarnesses(MatRadioButtonHarness)) {
      if (await radio.isChecked()) return radio.getValue();
    }
    return null;
  };

  // ─── Backend answers ───────────────────────────────────────────────

  async function answerListing(...folders: string[]) {
    const op = apollo.expectOne(ListSubdirectoriesDocument);
    op.flushData({ listSubdirectories: folders });
    await settle();
    return op.operation.variables['input'];
  }

  /** Walks from the root to `path`, one listing per level, and selects it. */
  async function chooseTarget(...path: string[]) {
    for (const name of path) {
      await answerListing(name);
      await openFolder(name);
    }
    await answerListing();
    await press('Select this directory');
  }

  async function answerPreflight(
    items: ReturnType<typeof fileItem>[],
    space: { spaceSufficient: boolean | null } = { spaceSufficient: true },
  ) {
    await press('Preflight Check');
    const op = apollo.expectOne(MigrationPreflightDocument);
    op.flushData({
      migrationPreflight: {
        __typename: 'MigrationPreflightResult',
        valid: items.every(item => item.result.valid) && space.spaceSufficient !== false,
        totalSize: String(items.length * 1000),
        spaceAvailable: space.spaceSufficient === false ? '500' : '1000000',
        spaceSufficient: space.spaceSufficient,
        items,
      },
    });
    await settle();
    return op.operation.variables['input'];
  }

  async function startAndAnswer(answer: {
    migrationId: string | null;
    created: number;
    skipped?: { sourceVideoId: string; reason: string }[];
  }) {
    await press('Start Migration');
    const op = apollo.expectOne(CreateMigrationDocument);
    const tasks = Array.from({ length: answer.created }, () => aMigrationTask({ migrationId: answer.migrationId ?? undefined }));
    op.flushData({
      createMigration: {
        __typename: 'CreateMigrationResult',
        migrationId: answer.migrationId,
        tasks,
        skipped: (answer.skipped ?? []).map(skip => ({ __typename: 'SkippedMigrationSource', ...skip })),
      },
    });
    await settle();
    return { input: op.operation.variables['input'], tasks };
  }

  const sentInput = async () => {
    await press('Start Migration');
    return apollo.expectOne(CreateMigrationDocument).operation.variables['input'];
  };

  // ─── Scenarios ─────────────────────────────────────────────────────

  describe('choosing the target directory', () => {
    it('opens on the root listing, A to Z, asking for folder names only', async () => {
      /*
        Given the panel is opened for one video
        When the root listing arrives with folders "b-dir" and "A-dir"
        Then only the folder names were asked for, not the contents of the directory
        And the list shows "A-dir" then "b-dir"
      */
      await openPanel([video('v1')]);
      apollo.expectNone(BrowseDirectoryDocument);

      const listed = await answerListing('b-dir', 'A-dir');

      expect(listed).toEqual({ relativePath: undefined });
      expect(shownFolders()).toEqual(['A-dir', 'b-dir']);
    });

    it('asks again each time a folder is opened, without showing the earlier answer', async () => {
      /*
        Given "local" was listed with folder "old" and the user went back to the root
        When the user opens "local" again
        Then nothing is shown until the backend answers
        And the new answer, "new", is what is listed
      */
      await openPanel([video('v1')]);
      await answerListing('local');
      await openFolder('local');
      await answerListing('old');
      breadcrumbButtons()[0].click();
      await settle();
      await answerListing('local');

      await openFolder('local');
      expect(shownFolders()).toEqual([]);

      await answerListing('new');
      expect(shownFolders()).toEqual(['new']);
    });

    it('walks into folders and back through the breadcrumb', async () => {
      /*
        Given the root listing shows folder "local"
        When the user opens "local" and then its folder "movies"
        Then "local/movies" is listed and the breadcrumb shows "local" and "movies"
        When the user clicks "local" in the breadcrumb
        Then "local" is listed again
      */
      await openPanel([video('v1')]);
      await answerListing('local');

      await openFolder('local');
      expect((await answerListing('movies')).relativePath).toBe('local');
      await openFolder('movies');
      expect((await answerListing()).relativePath).toBe('local/movies');
      expect(breadcrumb()).toEqual(['local', 'movies']);

      breadcrumbButtons()[1].click();
      await settle();
      expect(breadcrumb()).toEqual(['local']);
      expect((await answerListing('movies')).relativePath).toBe('local');
      expect(shownFolders()).toEqual(['movies']);
    });

    it('ignores a listing that arrives after the user has moved on', async () => {
      /*
        Given the user opened folder "slow" from the root
        When the user goes back to the root before "slow" has been listed
        And the listing for "slow" arrives late
        Then the root listing is still shown
      */
      await openPanel([video('v1')]);
      await answerListing('slow', 'other');
      await openFolder('slow');
      const slow = apollo.expectOne(ListSubdirectoriesDocument);

      breadcrumbButtons()[0].click();
      await settle();
      await answerListing('slow', 'other');
      slow.flushData({ listSubdirectories: ['inside-slow'] });
      await settle();

      expect(breadcrumb()).toEqual([]);
      expect(shownFolders()).toEqual(['other', 'slow']);
    });

    it('filters folders by a case-insensitive keyword and resets it on navigation', async () => {
      /*
        Given a listing with folders "Movies", "MUSIC" and "Photos"
        When the user types "mu" into the folder filter
        Then only "MUSIC" is shown
        When the user types "zzz"
        Then the list says there are no matching folders
        When the user opens a folder
        Then the filter is empty again
      */
      await openPanel([video('v1')]);
      await answerListing('Movies', 'MUSIC', 'Photos');

      await typeFilter('mu');
      expect(shownFolders()).toEqual(['MUSIC']);

      await typeFilter('zzz');
      expect(shownFolders()).toEqual([]);
      expect(text()).toContain('No matching folders');

      await typeFilter('mu');
      await openFolder('MUSIC');
      await answerListing('jazz');
      expect(filterValue()).toBe('');
      expect(shownFolders()).toEqual(['jazz']);
    });

    it('sorts folders Z to A on request and keeps that order in other folders', async () => {
      /*
        Given a listing with folders "a", "b" and "c"
        When the user toggles the sort
        Then the folders are shown "c", "b", "a"
        When the user opens "c" and it holds folders "x" and "y"
        Then they are shown "y", "x"
      */
      await openPanel([video('v1')]);
      await answerListing('b', 'a', 'c');

      await toggleSort();
      expect(shownFolders()).toEqual(['c', 'b', 'a']);

      await openFolder('c');
      await answerListing('x', 'y');
      expect(shownFolders()).toEqual(['y', 'x']);
    });

    it('only allows a resource directory or a folder in it as the target', async () => {
      /*
        Given the panel shows the root listing
        Then "Select this directory", "New folder" and "Preflight Check" are disabled
        When the user opens the category "local"
        Then all three are still disabled, as a category is not a real directory
        When the user opens its resource directory "movies"
        Then "Select this directory" and "New folder" are enabled
        When the user selects it
        Then the target "local/movies" is shown and "Preflight Check" is enabled
      */
      const available = async () => ({
        select: await isEnabled('Select this directory'),
        create: await isEnabled('New folder'),
        check: await isEnabled('Preflight Check'),
      });
      await openPanel([video('v1')]);
      await answerListing('local');
      expect(await available()).toEqual({ select: false, create: false, check: false });

      await openFolder('local');
      await answerListing('movies');
      expect(await available()).toEqual({ select: false, create: false, check: false });

      await openFolder('movies');
      await answerListing();
      expect(await available()).toEqual({ select: true, create: true, check: false });

      await press('Select this directory');
      expect(text()).toContain('Target: local/movies');
      expect(await isEnabled('Preflight Check')).toBe(true);
    });
  });

  describe('creating a folder while choosing the target', () => {
    let scrollIntoView: ReturnType<typeof vi.fn>;

    // jsdom has no layout and so no scrollIntoView at all.
    beforeEach(() => {
      scrollIntoView = vi.fn();
      Element.prototype.scrollIntoView = scrollIntoView as unknown as Element['scrollIntoView'];
    });
    afterEach(() => {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    });

    const nameInputs = () => [...element().querySelectorAll<HTMLInputElement>('input[aria-label="Folder name"]')];
    const nameInput = () => nameInputs()[0];
    const formRow = () => element().querySelector('app-new-folder-row');
    const iconButton = (label: string) => element().querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!;
    const lastScrolledTo = () => scrollIntoView.mock.contexts.at(-1) as Element;

    /** Opens the panel in "local/movies", which holds `folders`. */
    async function openIn(...folders: string[]) {
      await openPanel([video('v1')]);
      await answerListing('local');
      await openFolder('local');
      await answerListing('movies');
      await openFolder('movies');
      await answerListing(...folders);
    }

    async function typeName(name: string) {
      nameInput().value = name;
      nameInput().dispatchEvent(new Event('input'));
      await settle();
    }

    /** What Enter in the only field of a form does in a browser. */
    async function pressEnter() {
      nameInput().closest('form')!.requestSubmit();
      await settle();
    }

    async function requestFolder(name: string): Promise<TestOperation> {
      await press('New folder');
      await typeName(name);
      iconButton('Create folder').click();
      await settle();
      return apollo.expectOne(CreateDirectoryDocument);
    }

    async function answerCreated(op: TestOperation, name: string) {
      op.flushData({
        createDirectory: { __typename: 'DirectoryMutationResult', success: true, name, path: `local/movies/${name}` },
      });
      await settle();
    }

    it('cannot be started while the folders are loading or could not be listed', async () => {
      /*
        Given the user has opened "local/movies" and it has not been listed yet
        Then there is no "New folder" button
        When the listing fails
        Then there still is none
      */
      const newFolderButtons = () => loader.getAllHarnesses(MatButtonHarness.with({ text: /New folder/ }));
      await openPanel([video('v1')]);
      await answerListing('local');
      await openFolder('local');
      await answerListing('movies');
      await openFolder('movies');
      expect(await newFolderButtons()).toHaveLength(0);

      apollo.expectOne(ListSubdirectoriesDocument).flush({ errors: [{ message: 'Error accessing directory' }] });
      await settle();

      expect(text()).toContain('Failed to load directories');
      expect(await newFolderButtons()).toHaveLength(0);
    });

    it.each([{ folders: ['a', 'b'] }, { folders: [] }])(
      'adds one focused row for the name below the folders $folders',
      async ({ folders }) => {
        /*
          Given "local/movies" holds two folders, or none at all
          When the user clicks "New folder"
          Then a row with a name field follows the folders, is scrolled to, and has the focus
          And an empty directory no longer says it has no subdirectories
          When the user clicks "New folder" again
          Then there is still one such row
        */
        await openIn(...folders);

        await press('New folder');

        expect(shownFolders()).toEqual(folders);
        expect(formRow()!.nextElementSibling).toBeNull();
        expect(formRow()!.contains(lastScrolledTo()) || lastScrolledTo() === formRow()).toBe(true);
        expect(document.activeElement).toBe(nameInput());
        expect(text()).not.toContain('No subdirectories');

        await press('New folder');
        expect(nameInputs()).toHaveLength(1);
      },
    );

    it('brings the whole row back into view while the name is typed', async () => {
      /*
        Given the row for a new folder is still being scrolled to
        When the user types, which makes the browser stop there and show the field alone
        Then the whole row is scrolled into view, with the line its error is shown on
      */
      await openIn('a', 'b');
      await press('New folder');
      scrollIntoView.mockClear();

      await typeName('T');

      expect(lastScrolledTo()).toBe(formRow());
    });

    it('keeps the row at the bottom whatever is filtered or sorted', async () => {
      /*
        Given the user is naming a new folder "Trips" below folders "a" and "b"
        When the user filters by "zzz" and then clears it and reverses the sort
        Then the row stays last with the name typed so far
      */
      await openIn('a', 'b');
      await press('New folder');
      await typeName('Trips');

      await typeFilter('zzz');
      expect(shownFolders()).toEqual([]);
      expect(nameInput().value).toBe('Trips');

      await typeFilter('');
      await toggleSort();
      expect(shownFolders()).toEqual(['b', 'a']);
      expect(formRow()!.nextElementSibling).toBeNull();
      expect(nameInput().value).toBe('Trips');
    });

    it('is given up with the cancel button or Escape, leaving the dialog open', async () => {
      /*
        Given the user is naming a new folder
        When the user clicks its cancel button
        Then the row is gone, and nothing was requested
        When the user starts again and presses Escape in the name field
        Then the row is gone, and the key never reaches the dialog
      */
      const escapes = vi.fn();
      document.addEventListener('keydown', escapes);
      try {
        await openIn('a');
        await press('New folder');
        iconButton('Cancel new folder').click();
        await settle();
        expect(formRow()).toBeNull();

        await press('New folder');
        nameInput().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
        await settle();
        expect(formRow()).toBeNull();
        expect(escapes).not.toHaveBeenCalled();
        expect(close).not.toHaveBeenCalled();
        apollo.expectNone(CreateDirectoryDocument);
      } finally {
        document.removeEventListener('keydown', escapes);
      }
    });

    it.each([
      { name: '  ', message: 'A folder name is required' },
      { name: 'a/b', message: 'cannot contain "/"' },
      { name: '@eaDir', message: 'reserved for the system' },
    ])('refuses the name "$name" and says why', async ({ name, message }) => {
      /*
        Given the user is naming a new folder
        Then no error is shown yet
        When the user types a blank name, one with a separator, or one the system reserves
        Then the reason is shown, the create button is disabled, and Enter requests nothing
      */
      await openIn('a');
      await press('New folder');
      expect(formRow()!.querySelector('[role="alert"]')).toBeNull();

      await typeName(name);

      expect(formRow()!.querySelector('[role="alert"]')!.textContent).toContain(message);
      expect(iconButton('Create folder').disabled).toBe(true);
      await pressEnter();
      apollo.expectNone(CreateDirectoryDocument);
    });

    it('requests the trimmed name once, on Enter', async () => {
      /*
        Given the user typed "  Trips  " as the new folder's name in "local/movies"
        When the user presses Enter twice
        Then folder "Trips" is requested once in "local/movies"
        And until it is answered the field cannot be edited and both buttons are disabled
      */
      await openIn('a');
      await press('New folder');
      await typeName('  Trips  ');

      await pressEnter();
      await pressEnter();

      const op = apollo.expectOne(CreateDirectoryDocument);
      expect(op.operation.variables['input']).toEqual({ parentPath: { relativePath: 'local/movies' }, name: 'Trips' });
      expect(nameInput().readOnly).toBe(true);
      expect([iconButton('Create folder').disabled, iconButton('Cancel new folder').disabled]).toEqual([true, true]);
    });

    it('turns into an ordinary folder in its sorted place', async () => {
      /*
        Given "local/movies" holds "a" and "z", and "local/movies" is not the chosen target
        When the user creates folder "Trips"
        Then a success toast names it and the form row is gone
        And the list reads "a", "Trips", "z", scrolled to "Trips", without being requested again
        And the user is still in "local/movies" with no target chosen
        When the user opens "Trips"
        Then "local/movies/Trips" is listed
      */
      await openIn('a', 'z');

      await answerCreated(await requestFolder('Trips'), 'Trips');

      expect(toast).toHaveBeenCalledExactlyOnceWith('Folder "Trips" created.', ToastType.Success);
      expect(formRow()).toBeNull();
      expect(shownFolders()).toEqual(['a', 'Trips', 'z']);
      expect(lastScrolledTo()).toBe(folderButtons()[1]);
      apollo.expectNone(ListSubdirectoriesDocument);
      expect(breadcrumb()).toEqual(['local', 'movies']);
      expect(text()).not.toContain('Target:');

      await openFolder('Trips');
      expect((await answerListing()).relativePath).toBe('local/movies/Trips');
    });

    it('clears a filter that would hide the new folder, and keeps one that would not', async () => {
      /*
        Given the folders are filtered by "tri"
        When the user creates folder "Trips"
        Then the filter still reads "tri"
        When the user creates folder "Music"
        Then the filter is cleared and all folders are shown
      */
      await openIn('a');
      await typeFilter('tri');

      await answerCreated(await requestFolder('Trips'), 'Trips');
      expect(filterValue()).toBe('tri');
      expect(shownFolders()).toEqual(['Trips']);

      await answerCreated(await requestFolder('Music'), 'Music');
      expect(filterValue()).toBe('');
      expect(shownFolders()).toEqual(['a', 'Music', 'Trips']);
    });

    it.each([
      {
        outcome: 'the backend refuses the name',
        answer: (op: TestOperation) => op.flush({ errors: [{ message: "'Trips' already exists" }] }),
        message: 'already exists',
      },
      {
        outcome: 'the folder was not created',
        answer: (op: TestOperation) => op.flushData({
          createDirectory: { __typename: 'DirectoryMutationResult', success: false, name: 'Trips', path: '' },
        }),
        message: 'Failed to create the folder',
      },
    ])('keeps the row and its name when $outcome', async ({ answer, message }) => {
      /*
        Given the user asked for folder "Trips"
        When the backend refuses it, or reports it was not created
        Then one error toast says so
        And the row is still there with "Trips", ready to be sent again
        And no folder was added
      */
      await openIn('a');
      const op = await requestFolder('Trips');

      answer(op);
      await settle();

      expect(toast).toHaveBeenCalledExactlyOnceWith(expect.stringContaining(message), ToastType.Error);
      expect(nameInput().value).toBe('Trips');
      expect(nameInput().readOnly).toBe(false);
      expect(iconButton('Create folder').disabled).toBe(false);
      expect(shownFolders()).toEqual(['a']);
    });

    it('is dropped on navigation, and a late answer does not touch the new listing', async () => {
      /*
        Given the user asked for folder "Trips" in "local/movies"
        When the user goes up to "local" before the backend answers
        Then the form row is gone
        When the backend reports "Trips" was created
        Then a toast still says so, but "local" lists only "movies"
      */
      await openIn('a');
      const op = await requestFolder('Trips');

      breadcrumbButtons()[1].click();
      await settle();
      await answerListing('movies');
      expect(formRow()).toBeNull();

      await answerCreated(op, 'Trips');
      expect(toast).toHaveBeenCalledExactlyOnceWith('Folder "Trips" created.', ToastType.Success);
      expect(shownFolders()).toEqual(['movies']);
    });
  });

  describe('moving one video', () => {
    beforeEach(async () => {
      await openPanel([video('v1', 'clip.mp4')]);
      await chooseTarget('local', 'dst');
    });

    it('checks and creates a migration of one file the same way as of several', async () => {
      /*
        F5
        Given video "v1" (clip.mp4) in "local/src" and target "local/dst" is chosen
        When the preflight check finds no problem
        Then the preflight was sent with sourceVideoIds ["v1"]
        And the panel says 1 file is ready and "Start Migration" is enabled
        When the user starts the migration and the backend creates migration "m1" with one task
        Then the migration was created with sourceVideoIds ["v1"] and no conflict strategy
        And "m1" is tracked with its task, a success toast is shown, and the panel closes reporting success
      */
      const checked = await answerPreflight([fileItem('v1')]);
      expect(checked).toEqual({ sourceVideoIds: ['v1'], targetDirRelativePath: { relativePath: 'local/dst' } });
      expect(text()).toContain('1 file(s) ready to migrate');
      expect(await isEnabled('Start Migration')).toBe(true);

      const { input, tasks } = await startAndAnswer({ migrationId: 'm1', created: 1 });

      expect(input).toEqual({ sourceVideoIds: ['v1'], targetDirRelativePath: { relativePath: 'local/dst' } });
      expect(trackMigration).toHaveBeenCalledExactlyOnceWith('m1', tasks);
      expect(toast).toHaveBeenCalledExactlyOnceWith(expect.stringContaining('1 migration task created'), ToastType.Success);
      expect(close).toHaveBeenCalledExactlyOnceWith(true);
    });

    it('asks how to handle a namesake, defaulting to rename', async () => {
      /*
        Given a target is chosen
        When the preflight check finds a file with the same name in the target
        Then the row names clip.mp4 and rename is preselected, and "Start Migration" is enabled
        When the user picks skip
        Then "Start Migration" is disabled, since nothing would be left to send
        When the user picks overwrite and starts the migration
        Then the migration is created with the overwrite strategy
      */
      await answerPreflight([fileItem('v1', { conflictExists: true })]);
      expect(text()).toContain('1 file(s) have a namesake in the target directory');
      expect(await checkedStrategy()).toBe('rename');
      expect(await isEnabled('Start Migration')).toBe(true);

      await pickStrategy('Skip');
      expect(await isEnabled('Start Migration')).toBe(false);

      await pickStrategy('Overwrite');
      expect((await sentInput()).conflictStrategy).toBe('overwrite');
    });

    it('shows why a video that failed a check is left out, and blocks the migration', async () => {
      /*
        F5
        Given a target is chosen
        When the preflight check reports the video is already being migrated
        Then its row reads "clip.mp4 — already being migrated"
        And "Start Migration" is disabled
      */
      await answerPreflight([
        fileItem('v1', { valid: false, alreadyMigrating: true, errorMessage: 'the file already has an active migration task' }),
      ]);

      expect(text()).toContain('clip.mp4 — already being migrated');
      expect(await isEnabled('Start Migration')).toBe(false);
    });

    it('blocks a video that does not fit in the target', async () => {
      /*
        Given a target is chosen
        When the preflight check reports insufficient space
        Then the panel says so and "Start Migration" is disabled
      */
      await answerPreflight([fileItem('v1')], { spaceSufficient: false });

      expect(text()).toContain('Insufficient space');
      expect(await isEnabled('Start Migration')).toBe(false);
    });

    it('stays open and tells why when the backend skips the only video', async () => {
      /*
        F5
        Given the preflight check passed
        When the user starts the migration and the backend creates nothing,
          skipping "v1" because it is "already being migrated"
        Then an error toast says no migration task was created, naming clip.mp4 and the reason
        And the panel stays open and tracks nothing
      */
      await answerPreflight([fileItem('v1')]);

      await startAndAnswer({
        migrationId: null,
        created: 0,
        skipped: [{ sourceVideoId: 'v1', reason: 'already being migrated' }],
      });

      expect(toast).toHaveBeenCalledExactlyOnceWith(
        'No migration task was created. clip.mp4: already being migrated', ToastType.Error,
      );
      expect(close).not.toHaveBeenCalled();
      expect(trackMigration).not.toHaveBeenCalled();
    });

    it('goes back to choosing a target with the choice kept and the strategy dropped', async () => {
      /*
        Given the preflight check found a namesake and the user picked overwrite
        When the user goes back
        Then the folder list is shown again with the chosen target still shown
        When the user runs the check again and the namesake is gone
        And the user starts the migration
        Then the migration is created without a conflict strategy
      */
      await answerPreflight([fileItem('v1', { conflictExists: true })]);
      await pickStrategy('Overwrite');

      await press('Back');
      expect(text()).toContain('Select target directory');
      expect(text()).toContain('Target: local/dst');

      await answerPreflight([fileItem('v1')]);
      expect((await sentInput()).conflictStrategy).toBeUndefined();
    });
  });

  describe('moving several videos', () => {
    const names = ['a', 'b', 'c', 'd', 'e', 'f'];

    async function openMany(count: number) {
      await openPanel(names.slice(0, count).map(n => video(n, `${n}.mp4`)));
      await chooseTarget('local', 'dst');
    }

    it('sorts the files into ready, conflicting and left out', async () => {
      /*
        Given six videos are moved to "local/dst"
        When the preflight check finds two ready, two with a namesake,
          one already in the target and one already being migrated, with enough space in total
        Then the panel says 2 files are ready and 2 have a namesake, naming the two
        And it says 2 files will be left out, naming each with its reason
        And rename is preselected
      */
      await openMany(6);

      await answerPreflight([
        ready('a'), conflicting('b'), alreadyThere('c'), ready('d'), alreadyMigrating('e'), conflicting('f'),
      ]);

      expect(text()).toContain('2 file(s) ready to migrate');
      expect(text()).toContain('2 file(s) have a namesake in the target directory');
      expect(text()).toContain('2 file(s) will be left out');
      expect(text()).toContain('c.mp4 — already in the target directory');
      expect(text()).toContain('e.mp4 — already being migrated');
      const conflictList = [...element().querySelectorAll('li')].map(li => li.textContent!.trim());
      expect(conflictList).toEqual(expect.arrayContaining(['b.mp4', 'f.mp4']));
      expect(await checkedStrategy()).toBe('rename');
    });

    it('sends the ready and conflicting files with the chosen strategy, never the left-out ones', async () => {
      /*
        Given the preflight check found two ready, two with a namesake and one left out
        When the user picks overwrite and starts the migration
        Then the migration is created for the four ready and conflicting files with the overwrite strategy
      */
      await openMany(5);
      await answerPreflight([ready('a'), conflicting('b'), alreadyMigrating('c'), ready('d'), conflicting('e')]);

      await pickStrategy('Overwrite');

      expect(await sentInput()).toEqual({
        sourceVideoIds: ['a', 'd', 'b', 'e'],
        targetDirRelativePath: { relativePath: 'local/dst' },
        conflictStrategy: 'overwrite',
      });
    });

    it('sends only the ready files when the user skips the conflicting ones', async () => {
      /*
        Given the preflight check found two ready and two with a namesake
        When the user picks skip and starts the migration
        Then the migration is created for the two ready files only
      */
      await openMany(4);
      await answerPreflight([conflicting('a'), ready('b'), conflicting('c'), ready('d')]);

      await pickStrategy('Skip');
      const input = await sentInput();

      expect(input.sourceVideoIds).toEqual(['b', 'd']);
    });

    it('sends no strategy when nothing conflicts', async () => {
      /*
        Given the preflight check found three ready files and nothing else
        Then no conflict strategy is offered
        When the user starts the migration
        Then the migration is created for the three files without a conflict strategy
      */
      await openMany(3);
      await answerPreflight([ready('a'), ready('b'), ready('c')]);

      expect(await loader.getAllHarnesses(MatRadioButtonHarness)).toHaveLength(0);
      const input = await sentInput();

      expect(input.sourceVideoIds).toEqual(['a', 'b', 'c']);
      expect(input.conflictStrategy).toBeUndefined();
    });

    it('blocks a migration that does not fit or has nothing to send', async () => {
      /*
        Given three videos are moved
        When the preflight check reports two ready files but not enough space for them together
        Then "Start Migration" is disabled
        When instead every file is left out
        Then "Start Migration" is disabled
        When instead every file has a namesake and the user picks skip
        Then "Start Migration" is disabled
      */
      await openMany(3);

      await answerPreflight([ready('a'), ready('b'), alreadyThere('c')], { spaceSufficient: false });
      expect(text()).toContain('Insufficient space');
      expect(await isEnabled('Start Migration')).toBe(false);

      await press('Back');
      await answerPreflight([alreadyThere('a'), alreadyMigrating('b'), alreadyThere('c')]);
      expect(await isEnabled('Start Migration')).toBe(false);

      await press('Back');
      await answerPreflight([conflicting('a'), conflicting('b'), conflicting('c')]);
      expect(await isEnabled('Start Migration')).toBe(true);
      await pickStrategy('Skip');
      expect(await isEnabled('Start Migration')).toBe(false);
    });

    it('reports which files the backend skipped and tracks the migration', async () => {
      /*
        Given the preflight check found three ready files
        When the user starts the migration and the backend creates two tasks
          and skips "c.mp4" because it is "already being migrated"
        Then a warning toast says 2 tasks were created and 1 skipped, naming "c.mp4" and the reason
        And the migration is tracked with its two tasks
        And the panel closes reporting success
      */
      await openMany(3);
      await answerPreflight([ready('a'), ready('b'), ready('c')]);

      const { tasks } = await startAndAnswer({
        migrationId: 'migration-1',
        created: 2,
        skipped: [{ sourceVideoId: 'c', reason: 'already being migrated' }],
      });

      expect(toast).toHaveBeenCalledExactlyOnceWith(
        expect.stringMatching(/2 migration tasks created, 1 skipped\. c\.mp4: already being migrated/),
        ToastType.Warning,
      );
      expect(trackMigration).toHaveBeenCalledExactlyOnceWith('migration-1', tasks);
      expect(close).toHaveBeenCalledExactlyOnceWith(true);
    });

    it('stays open when the backend creates no task at all', async () => {
      /*
        Given the preflight check found two ready files
        When the user starts the migration and the backend skips both
        Then an error toast says no migration task was created, naming both files and reasons
        And the panel stays open and tracks nothing
      */
      await openMany(2);
      await answerPreflight([ready('a'), ready('b')]);

      await startAndAnswer({
        migrationId: null,
        created: 0,
        skipped: [
          { sourceVideoId: 'a', reason: 'source file does not exist' },
          { sourceVideoId: 'b', reason: 'already being migrated' },
        ],
      });

      expect(toast).toHaveBeenCalledExactlyOnceWith(
        'No migration task was created. a.mp4: source file does not exist; b.mp4: already being migrated',
        ToastType.Error,
      );
      expect(trackMigration).not.toHaveBeenCalled();
      expect(close).not.toHaveBeenCalled();
    });
  });
});
