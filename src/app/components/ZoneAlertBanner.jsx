import { useState, useEffect, useCallback } from 'react';
import { AlertTriangle, X, Bell, BellOff } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { alertApi, severityConfig, recommendationConfig } from '../services/zoneApi';

export function ZoneAlertBanner({ autoHideDelay = 15000, onViewZoneMonitor }) {
  const { t } = useLanguage();
  const [alerts, setAlerts] = useState([]);
  const [dismissed, setDismissed] = useState(new Set());
  const [loading, setLoading] = useState(true);

  const fetchUnreadAlerts = useCallback(async () => {
    try {
      const data = await alertApi.getAlerts({ is_read: false, limit: 10 });
      setAlerts(data.alerts || []);
    } catch (err) {
      console.error('Banner: Error fetching alerts:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUnreadAlerts();
    const interval = setInterval(fetchUnreadAlerts, 30000);
    return () => clearInterval(interval);
  }, [fetchUnreadAlerts]);

  const handleDismiss = (alertId) => {
    setDismissed((prev) => new Set([...prev, alertId]));
    alertApi.updateAlert(alertId, { is_read: true }).catch(() => {});
  };

  const handleDismissAll = () => {
    const unreadIds = visibleAlerts.map((a) => a.alert_id);
    setDismissed((prev) => {
      const next = new Set(prev);
      unreadIds.forEach((id) => next.add(id));
      return next;
    });
    alertApi.markAllRead(unreadIds).catch(() => {});
  };

  const visibleAlerts = alerts.filter((a) => !dismissed.has(a.alert_id));
  const criticalAlerts = visibleAlerts.filter((a) => a.severity === 'CRITICAL' || a.severity === 'HIGH');

  if (loading) return null;
  if (visibleAlerts.length === 0) return null;

  const bannerColor = criticalAlerts.length > 0
    ? { bg: 'bg-red-600', hover: 'hover:bg-red-700', border: 'border-red-700', text: 'text-white' }
    : { bg: 'bg-orange-500', hover: 'hover:bg-orange-600', border: 'border-orange-600', text: 'text-white' };

  return (
    <div className="fixed top-0 left-0 right-0 z-[9999] space-y-1.5 px-4 pt-2 pointer-events-none">
      {visibleAlerts.slice(0, 3).map((alert) => {
        const sev = severityConfig[alert.severity?.toUpperCase()] || severityConfig.MEDIUM;
        const isCritical = alert.severity === 'CRITICAL';

        return (
          <div
            key={alert.alert_id}
            className={`${bannerColor.bg} ${bannerColor.text} rounded-xl shadow-2xl border-l-4 pointer-events-auto overflow-hidden ${isCritical ? 'border-red-300 animate-pulse' : 'border-orange-300'}`}
          >
            <div className="flex items-center gap-3 px-4 py-3">
              <div className="flex-shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-0.5">
                  <span className="text-xs font-bold uppercase tracking-wider opacity-80">
                    {isCritical ? t('criticalZoneAlert') : t('zoneAlert')}
                  </span>
                  {alert.flight_number && (
                    <span className="inline-flex items-center px-1.5 py-0.5 bg-white bg-opacity-20 text-xs font-bold rounded">
                      ✈️ {alert.flight_number}
                    </span>
                  )}
                </div>
                <p className="text-sm font-medium truncate leading-tight">
                  {alert.zone_name} — {alert.risk_type?.replace('_', ' ')}
                </p>
                <p className="text-xs opacity-80 truncate">{alert.message}</p>
                <div className="flex items-center gap-2 mt-1">
                  {alert.recommendation && (
                    <span className={`inline-flex items-center px-1.5 py-0.5 text-xs font-bold rounded ${isCritical ? 'bg-red-800' : 'bg-orange-700'}`}>
                      {recommendationConfig[alert.recommendation?.toUpperCase()]?.label || alert.recommendation}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                {onViewZoneMonitor && (
                  <button
                    onClick={() => {
                      handleDismiss(alert.alert_id);
                      onViewZoneMonitor();
                    }}
                    className="hidden sm:flex items-center gap-1 px-3 py-1.5 text-xs font-medium bg-white bg-opacity-20 hover:bg-opacity-30 rounded-lg transition-colors"
                  >
                    {t('viewDetails')}
                  </button>
                )}
                <button
                  onClick={() => handleDismiss(alert.alert_id)}
                  className="flex items-center justify-center w-8 h-8 rounded-lg hover:bg-white hover:bg-opacity-20 transition-colors"
                  aria-label={t('dismissAlert')}
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>
        );
      })}

      {visibleAlerts.length > 3 && (
        <div className="flex items-center justify-center pointer-events-auto">
          <button
            onClick={handleDismissAll}
            className="flex items-center gap-1 px-3 py-1 bg-gray-800 text-white text-xs rounded-full shadow-lg hover:bg-gray-900 transition-colors"
          >
            <BellOff className="w-3 h-3" />
            {t('dismissMoreAlerts').replace('{count}', visibleAlerts.length - 3)}
          </button>
        </div>
      )}
    </div>
  );
}

export default ZoneAlertBanner;
