import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Alert } from '../../core/models/alert';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-alert-detail',
  standalone: true,
  imports: [DatePipe, RouterLink],
  templateUrl: './alert-detail.html',
  styleUrl: './alert-detail.scss',
})
export class AlertDetail implements OnInit {
  private readonly api = inject(ApiService);
  private readonly route = inject(ActivatedRoute);
  readonly alert = signal<Alert | null>(null);
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    if (!Number.isSafeInteger(id) || id < 1) {
      this.loading.set(false);
      this.error.set('The requested alert identifier is invalid.');
      return;
    }
    this.api.getAlert(id).subscribe({
      next: (alert) => { this.alert.set(alert); this.loading.set(false); },
      error: () => { this.error.set('Unable to load this alert. It may no longer exist.'); this.loading.set(false); },
    });
  }
}
