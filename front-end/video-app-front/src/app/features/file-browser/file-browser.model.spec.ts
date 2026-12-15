import { FileBrowseNode } from '@core/api/browsing/browsing-api.model';
import { aBrowseNode } from '@testing/video-fixtures';
import { comparatorBySortOption, selectableVideoIds } from './file-browser.model';

describe('selectableVideoIds', () => {
  it('leaves out folders and videos a migration is holding', () => {
    /*
      Given a listing with folder "clips", videos "v1" and "v2" and video "busy" held by a migration
      When the selectable videos are asked for
      Then they are "v1" and "v2"
    */
    const listing = [
      aBrowseNode({ id: 'clips', isDir: true }),
      aBrowseNode({ id: 'v1' }),
      aBrowseNode({ id: 'busy', isLocked: true }),
      aBrowseNode({ id: 'v2' }),
    ];

    expect(selectableVideoIds(listing)).toEqual(['v1', 'v2']);
  });
});

describe('comparatorBySortOption', () => {
  it('sorts by size and by date in both directions, a missing size counting as 0', () => {
    /*
      Given a listing with videos of different sizes and modification dates, "unsized" having no size
      When it is sorted by size or by date, ascending and descending
      Then the videos come in that order
      And "unsized" is taken for the smallest
    */
    const listing: FileBrowseNode[] = [
      aBrowseNode({ id: 'middle', size: 200, lastModifyTime: 30 }),
      aBrowseNode({ id: 'unsized', size: undefined, lastModifyTime: 20 }),
      aBrowseNode({ id: 'large', size: 1000, lastModifyTime: 10 }),
      aBrowseNode({ id: 'small', size: 5, lastModifyTime: 100 }),
    ];
    const sorted = (index: number, ascending: boolean) =>
      [...listing].sort(comparatorBySortOption({ index, order: ascending })).map(item => item.node.id);

    expect(sorted(1, true)).toEqual(['unsized', 'small', 'middle', 'large']);
    expect(sorted(1, false)).toEqual(['large', 'middle', 'small', 'unsized']);
    expect(sorted(2, true)).toEqual(['large', 'unsized', 'middle', 'small']);
    expect(sorted(2, false)).toEqual(['small', 'middle', 'unsized', 'large']);
  });
});
