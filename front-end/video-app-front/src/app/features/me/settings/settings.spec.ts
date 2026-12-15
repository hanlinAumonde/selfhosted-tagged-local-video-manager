import { TestBed } from '@angular/core/testing';

import { Settings } from './settings';

describe('Settings', () => {
  it('is a placeholder for now', async () => {
    /*
      Given the settings page is opened
      Then it says "Settings coming soon"
    */
    const fixture = TestBed.createComponent(Settings);
    await fixture.whenStable();

    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Settings coming soon');
  });
});
