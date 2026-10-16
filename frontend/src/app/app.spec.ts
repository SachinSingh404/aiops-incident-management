import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';

describe('Application shell', () => {
  it('renders the product name and feature navigation', async () => {
    TestBed.configureTestingModule({ imports: [App], providers: [provideRouter([])] });
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('AIOps Incident Management');
    expect([...element.querySelectorAll('nav a')].map((a) => a.getAttribute('href'))).toEqual([
      '/dashboard',
      '/incidents',
      '/alerts',
      '/reports',
    ]);
  });
});
