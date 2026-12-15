import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatMenuHarness } from '@angular/material/menu/testing';

import { BarMenu } from './bar-menu';

describe('BarMenu', () => {
  let fixture: ComponentFixture<BarMenu<string>>;

  const menu = () => TestbedHarnessEnvironment.loader(fixture).getHarness(MatMenuHarness);

  beforeEach(async () => {
    fixture = TestBed.createComponent<BarMenu<string>>(BarMenu);
    fixture.componentRef.setInput('label', 'Sort by');
    fixture.componentRef.setInput('options', [{ value: 'new', label: 'Newest' }, { value: 'long', label: 'Longest' }]);
    fixture.componentRef.setInput('current', 'long');
    await fixture.whenStable();
  });

  it('shows the option in use, and marks it among the others', async () => {
    /*
      Given the options "Newest" and "Longest" to sort by, "Longest" in use
      Then the button says "Longest", and is named "Sort by: Longest"
      When the user opens the menu
      Then "Longest" is the one checked
    */
    expect(await (await menu()).getTriggerText()).toContain('Longest');
    expect(fixture.nativeElement.querySelector('button').getAttribute('aria-label')).toBe('Sort by: Longest');

    await (await menu()).open();
    const items = await (await menu()).getItems();
    const checked = await Promise.all(items.map(async item =>
      [await item.getText(), await (await item.host()).getAttribute('aria-checked')]));
    expect(checked).toEqual([['Newest', 'false'], ['Longest', 'true']]);
  });

  it('reports the option picked, unless it is the one in use', async () => {
    /*
      Given "Longest" is in use
      When the user picks "Longest"
      Then nothing is reported
      When the user picks "Newest"
      Then "new" is reported
    */
    const picked: string[] = [];
    fixture.componentInstance.picked.subscribe(value => picked.push(value));

    await (await menu()).clickItem({ text: 'Longest' });
    expect(picked).toEqual([]);

    await (await menu()).clickItem({ text: 'Newest' });

    expect(picked).toEqual(['new']);
  });
});
