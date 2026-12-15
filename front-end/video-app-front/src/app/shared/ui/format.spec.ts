import { formatDuration, formatFileSize } from './format';

describe('formatDuration', () => {
  it.each([
    [null, '0:00'],
    [59, '0:59'],
    [61, '1:01'],
    [3661, '1:01:01'],
  ])('shows %s seconds as %s', (seconds, shown) => {
    /*
      Given a video without a duration, or one of 59, 61 or 3661 seconds
      When its duration is shown
      Then it reads 0:00, 0:59, 1:01 or 1:01:01
    */
    expect(formatDuration(seconds)).toBe(shown);
  });
});

describe('formatFileSize', () => {
  it.each([
    [0, '0 B'],
    [1023, '1023 B'],
    [1024, '1 KB'],
    [1536, '1.5 KB'],
  ])('shows %s bytes as %s', (bytes, shown) => {
    /*
      Given a file of 0, 1023, 1024 or 1536 bytes
      When its size is shown
      Then it reads 0 B, 1023 B, 1 KB or 1.5 KB
    */
    expect(formatFileSize(bytes)).toBe(shown);
  });
});
