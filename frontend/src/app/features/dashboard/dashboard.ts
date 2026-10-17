import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { DatePipe } from '@angular/common';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { EMPTY, interval, switchMap } from 'rxjs';
import { ApiService } from '../../core/services/api.service';
import { ConnectionStatus } from '../../core/models/health';
import { IncidentDashboard } from '../../core/models/incident';
import { Placeholder } from '../../shared/components/placeholder';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [DatePipe, Placeholder, ReactiveFormsModule, RouterLink],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
})
export class Dashboard implements OnInit {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  readonly autoRefresh = new FormControl(false, { nonNullable: true });
  readonly status = signal<ConnectionStatus>('checking');
  readonly checkedAt = signal<Date | null>(null);
  readonly apiVersion = signal<string | null>(null);
  readonly incidentDashboard = signal<IncidentDashboard | null>(null);
  readonly incidentsUnavailable = signal(false);

  ngOnInit(): void {
    this.refreshDashboard();
    this.autoRefresh.valueChanges
      .pipe(
        switchMap((enabled) => (enabled ? interval(60_000) : EMPTY)),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(() => {
        if (this.status() !== 'checking') this.refreshDashboard();
      });
  }

  checkConnection(): void {
    this.status.set('checking');
    this.apiVersion.set(null);
    this.api
      .getHealth()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (health) => {
          this.status.set('connected');
          this.apiVersion.set(health.api_version);
          this.checkedAt.set(new Date());
        },
        error: () => {
          this.status.set('unavailable');
          this.checkedAt.set(new Date());
        },
      });
  }

  refreshDashboard(): void {
    this.checkConnection();
    this.incidentsUnavailable.set(false);
    this.api
      .getIncidentDashboard()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (dashboard) => this.incidentDashboard.set(dashboard),
        error: () => {
          this.incidentDashboard.set(null);
          this.incidentsUnavailable.set(true);
        },
      });
  }
}
