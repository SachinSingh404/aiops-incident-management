import { Component, input } from '@angular/core';

@Component({
  selector: 'app-placeholder',
  standalone: true,
  template: `<div class="empty-state">
    <span class="placeholder-label">Planned · Placeholder</span>
    <h3>{{ title() }}</h3>
    <p>{{ description() }}</p>
  </div>`,
  styles: `
    .empty-state {
      padding: 2.5rem 1.5rem;
      text-align: center;
      border: 1px dashed #c8d2e2;
      border-radius: 8px;
      background: #fafbfd;
    }
    h3 {
      font-size: 1rem;
      margin: 1rem 0 0.5rem;
    }
    p {
      color: #586780;
      max-width: 460px;
      margin: 0 auto;
      line-height: 1.6;
    }
    .placeholder-label {
      font-size: 0.75rem;
      color: #5d6680;
      background: #eaf0f8;
      padding: 0.3rem 0.6rem;
      border-radius: 4px;
    }
  `,
})
export class Placeholder {
  readonly title = input.required<string>();
  readonly description = input.required<string>();
}
