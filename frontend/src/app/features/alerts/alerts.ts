import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AlertPage, AlertStatus } from '../../core/models/alert';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-alerts',
  standalone: true,
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './alerts.html',
  styleUrl: './alerts.scss',
})
export class Alerts implements OnInit {
  private readonly api = inject(ApiService);
  readonly alerts = signal<AlertPage>({ items: [], total: 0, page: 1, page_size: 20 });
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);
  readonly filters = new FormGroup({
    status: new FormControl<AlertStatus | ''>('', { nonNullable: true }),
    source: new FormControl('', { nonNullable: true }),
    serviceName: new FormControl('', { nonNullable: true }),
    search: new FormControl('', { nonNullable: true }),
    sort: new FormControl<'last_received_at' | 'first_received_at'>('last_received_at', { nonNullable: true }),
    direction: new FormControl<'asc' | 'desc'>('desc', { nonNullable: true }),
  });

  ngOnInit(): void { this.loadAlerts(); }

  loadAlerts(): void {
    this.loading.set(true);
    this.error.set(null);
    const { status, source, serviceName, search, sort, direction } = this.filters.getRawValue();
    this.api.getAlertPage({
      page: this.alerts().page,
      pageSize: this.alerts().page_size,
      status: status || undefined,
      source: source.trim() || undefined,
      serviceName: serviceName.trim() || undefined,
      search: search.trim() || undefined,
      sort,
      direction,
    }).subscribe({
      next: (alerts) => { this.alerts.set(alerts); this.loading.set(false); },
      error: () => { this.error.set('Unable to load alerts. Confirm that the backend is running.'); this.loading.set(false); },
    });
  }

  applyFilters(): void {
    this.alerts.set({ ...this.alerts(), page: 1 });
    this.loadAlerts();
  }

  clearFilters(): void {
    this.filters.reset({ status: '', source: '', serviceName: '', search: '', sort: 'last_received_at', direction: 'desc' });
    this.alerts.set({ items: [], total: 0, page: 1, page_size: 20 });
    this.loadAlerts();
  }

  changePage(page: number): void {
    if (page < 1 || page > this.pageCount()) return;
    this.alerts.set({ ...this.alerts(), page });
    this.loadAlerts();
  }

  pageCount(): number {
    return Math.max(1, Math.ceil(this.alerts().total / this.alerts().page_size));
  }
}
