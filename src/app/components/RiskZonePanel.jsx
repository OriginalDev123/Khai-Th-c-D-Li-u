import { useState, useEffect, useCallback } from 'react';
import { Globe, AlertTriangle, Shield, CloudRain, RefreshCw, Filter, Eye, Zap } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { zoneApi, alertApi, severityConfig, riskTypeConfig, statusConfig, recommendationConfig } from '../services/zoneApi';

const RISK_ICONS = {
  'alert-triangle': AlertTriangle,
  'shield-alert': Shield,
  'cloud-lightning': CloudRain,
  'volcano': AlertTriangle,
  'globe': Globe,
};

// Helper function to translate region names
const translateRegion = (region, t) => {
  const regionMap = {
    'Europe': t('regionEurope'),
    'Asia': t('regionAsia'),
    'Middle East': t('regionMiddleEast'),
    'Americas': t('regionAmericas'),
    'Africa': t('regionAfrica'),
    'Oceania': t('regionOceania'),
  };
  return regionMap[region] || region;
};

function RiskZoneCard({ zone, onViewDetails, onSimulate }) {
  const { t } = useLanguage();
  const sev = severityConfig[zone.severity?.toUpperCase()] || severityConfig.LOW;
  const sevLabel = sev.label || zone.severity;
  const statusLabel = statusConfig[zone.status?.toUpperCase()]?.label || zone.status;
  const risk = riskTypeConfig[zone.risk_type?.toUpperCase()] || riskTypeConfig.CONFLICT;
  const IconComp = RISK_ICONS[zone.icon] || AlertTriangle;
  const translatedRegion = translateRegion(zone.region, t);

  const borderColor = {
    CRITICAL: 'border-l-red-500',
    HIGH: 'border-l-orange-500',
    MEDIUM: 'border-l-amber-500',
    LOW: 'border-l-green-500',
  }[zone.severity?.toUpperCase()] || 'border-l-gray-400';

  const timeAgo = (dateStr) => {
    if (!dateStr) return 'Không xác định';
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now - date;
    const diffMin = Math.floor(diffMs / 60000);
    if (diffMin < 1) return 'Vừa xong';
    if (diffMin < 60) return `${diffMin}p trước`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}h trước`;
    return `${Math.floor(diffHr / 24)}n trước`;
  };

  return (
    <div
      className={`bg-white rounded-xl shadow-sm border border-gray-100 border-l-4 ${borderColor} p-5 hover:shadow-md transition-all duration-300 group relative overflow-hidden flex flex-col`}
    >
      {zone.status === 'ACTIVE' && (
        <span className="absolute top-3 right-3">
          <span className="relative flex h-3 w-3">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-3 w-3 bg-red-500"></span>
          </span>
        </span>
      )}

      <div className="flex items-start gap-3 mb-3 flex-shrink-0">
        <div
          className="p-2.5 rounded-lg flex-shrink-0"
          style={{ backgroundColor: risk.color + '18' }}
        >
          <IconComp className="w-6 h-6" style={{ color: risk.color }} />
        </div>
        <div className="flex-1 min-w-0 overflow-hidden">
          <h3 className="font-semibold text-gray-900 text-sm leading-tight group-hover:text-blue-700 transition-colors break-words line-clamp-2">
            {zone.name}
          </h3>
          <p className="text-xs text-gray-500 mt-0.5 break-words truncate">{translatedRegion} - {zone.country_codes?.join(', ')}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 mb-3 flex-shrink-0">
        <span
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap"
          style={{ backgroundColor: risk.color + '18', color: risk.color }}
        >
          {risk.icon} {risk.label}
        </span>
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap ${sev.bgColor} ${sev.textColor}`}
        >
          {sevLabel}
        </span>
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap ${statusConfig[zone.status?.toUpperCase()]?.bgColor || 'bg-gray-100'} ${statusConfig[zone.status?.toUpperCase()]?.textColor || 'text-gray-800'}`}
        >
          {statusLabel}
        </span>
      </div>

      <div className="flex-1 min-h-0 mb-3">
        <p className="text-xs text-gray-600 line-clamp-3 leading-relaxed break-words overflow-hidden">
          {zone.description}
        </p>
      </div>

      {zone.affected_airports?.length > 0 && (
        <div className="mb-3 flex-shrink-0">
          <span className="text-xs text-gray-400">{t('affectedAirports')}: </span>
          <span className="text-xs text-gray-700 font-medium break-words">
            {zone.affected_airports.slice(0, 4).join(', ')}
            {zone.affected_airports.length > 4 && ` +${zone.affected_airports.length - 4}`}
          </span>
        </div>
      )}

      <div className="flex items-center justify-between pt-3 border-t border-gray-100 flex-shrink-0">
        <div className="flex items-center gap-2">
          <Globe className="w-3.5 h-3.5 text-gray-400" />
          <span className="text-xs text-gray-400">
            {zone.flight_route_impact_percent}% {t('impact')} - {timeAgo(zone.updated_at)}
          </span>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => onSimulate && onSimulate(zone)}
            className="flex items-center gap-1 px-2.5 py-1 text-xs bg-blue-50 hover:bg-blue-100 text-blue-700 rounded-lg transition-colors"
          >
            <RefreshCw className="w-3 h-3" />
            {t('update')}
          </button>
          <button
            onClick={() => onViewDetails && onViewDetails(zone)}
            className="flex items-center gap-1 px-2.5 py-1 text-xs bg-gray-50 hover:bg-gray-100 text-gray-700 rounded-lg transition-colors"
          >
            <Eye className="w-3 h-3" />
            {t('details')}
          </button>
        </div>
      </div>
    </div>
  );
}

function AlertItem({ alert, onMarkRead }) {
  const { t } = useLanguage();
  const sev = severityConfig[alert.severity?.toUpperCase()] || severityConfig.LOW;

  const timeAgo = (dateStr) => {
    if (!dateStr) return 'Không xác định';
    const date = new Date(dateStr);
    const now = new Date();
    const diffMin = Math.floor((now - date) / 60000);
    if (diffMin < 1) return 'Vừa xong';
    if (diffMin < 60) return `${diffMin}p trước`;
    return `${Math.floor(diffMin / 60)}h trước`;
  };

  return (
    <div
      className={`p-3 rounded-lg border ${alert.is_read ? 'bg-gray-50 border-gray-100' : 'bg-white border-gray-200'} hover:shadow-sm transition-all cursor-pointer`}
      onClick={() => !alert.is_read && onMarkRead && onMarkRead(alert.alert_id)}
    >
      <div className="flex items-start gap-2.5">
        <div
          className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5"
          style={{ backgroundColor: sev.color + '18' }}
        >
          <AlertTriangle className="w-4 h-4" style={{ color: sev.color }} />
        </div>
        <div className="flex-1 min-w-0 overflow-hidden">
          <div className="flex items-center justify-between mb-0.5 gap-2">
            <span className="text-xs font-semibold text-gray-800 truncate flex-1 min-w-0">
              {alert.zone_name}
            </span>
            <span className="text-xs text-gray-400 flex-shrink-0">{timeAgo(alert.created_at)}</span>
          </div>
          <p className="text-xs text-gray-600 line-clamp-3 leading-relaxed mb-1.5 break-words overflow-hidden">
            {alert.message}
          </p>
          <div className="flex items-center gap-2 flex-wrap">
            {alert.flight_number && (
              <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 bg-blue-50 text-blue-700 text-xs rounded font-medium">
                {alert.flight_number}
              </span>
            )}
            <span className={`inline-flex items-center px-1.5 py-0.5 text-xs rounded font-medium ${sev.bgColor} ${sev.textColor}`}>
              {sev.label || alert.severity}
            </span>
            {alert.recommendation && (
              <span className="text-xs text-gray-500 font-medium">
                {recommendationConfig[alert.recommendation?.toUpperCase()]?.label || alert.recommendation}
              </span>
            )}
          </div>
        </div>
        {!alert.is_read && (
          <span className="w-2 h-2 rounded-full bg-blue-500 flex-shrink-0 mt-2"></span>
        )}
      </div>
    </div>
  );
}

export function RiskZonePanel({ onZoneSelect, autoRefresh = true, refreshInterval = 30000 }) {
  const { t } = useLanguage();
  const [zones, setZones] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadingAlerts, setLoadingAlerts] = useState(true);
  const [error, setError] = useState(null);
  const [lastRefresh, setLastRefresh] = useState(new Date());

  const [filters, setFilters] = useState({
    status: '',
    risk_type: '',
    severity: '',
    region: '',
  });

  const fetchZones = useCallback(async () => {
    try {
      const data = await zoneApi.getZones({
        status: filters.status || undefined,
        risk_type: filters.risk_type || undefined,
        severity: filters.severity || undefined,
        region: filters.region || undefined,
        limit: 50,
        sort_by: 'severity',
        order: 'desc',
      });
      setZones(data.zones || []);
      setError(null);
      setLastRefresh(new Date());
    } catch (err) {
      console.error('Lỗi tải zones:', err);
      if (zones.length === 0) {
        setError(t('cannotLoadZones'));
      }
    } finally {
      setLoading(false);
    }
  }, [filters]);

  const fetchAlerts = useCallback(async () => {
    try {
      const data = await alertApi.getAlerts({ limit: 20 });
      setAlerts(data.alerts || []);
    } catch (err) {
      console.error('Loi tai alerts:', err);
    } finally {
      setLoadingAlerts(false);
    }
  }, []);

  useEffect(() => {
    fetchZones();
    fetchAlerts();
  }, [fetchZones, fetchAlerts]);

  useEffect(() => {
    if (!autoRefresh) return;
    const interval = setInterval(() => {
      fetchZones();
      fetchAlerts();
    }, refreshInterval);
    return () => clearInterval(interval);
  }, [autoRefresh, refreshInterval, fetchZones, fetchAlerts]);

  const handleSimulate = async (zone) => {
    try {
      await zoneApi.updateZone(zone.zone_id, {
        description: `[MO PHONG] ${zone.description}`,
        updated_at: new Date().toISOString(),
      });
      await fetchZones();
      await fetchAlerts();
    } catch (err) {
      console.error('Loi cap nhat:', err);
    }
  };

  const handleMarkAlertRead = async (alertId) => {
    try {
      await alertApi.updateAlert(alertId, { is_read: true });
      setAlerts((prev) => prev.map((a) => (a.alert_id === alertId ? { ...a, is_read: true } : a)));
    } catch (err) {
      console.error('Loi danh dau da doc:', err);
    }
  };

  const handleMarkAllRead = async () => {
    const unreadIds = alerts.filter((a) => !a.is_read).map((a) => a.alert_id);
    if (unreadIds.length === 0) return;
    try {
      await alertApi.markAllRead(unreadIds);
      setAlerts((prev) => prev.map((a) => ({ ...a, is_read: true })));
    } catch (err) {
      console.error('Loi danh dau tat ca:', err);
    }
  };

  const activeCount = zones.filter((z) => z.status === 'ACTIVE').length;
  const unreadCount = alerts.filter((a) => !a.is_read).length;

  const regions = [
    { value: 'Europe', label: t('regionEurope') },
    { value: 'Asia', label: t('regionAsia') },
    { value: 'Middle East', label: t('regionMiddleEast') },
    { value: 'Americas', label: t('regionAmericas') },
    { value: 'Africa', label: t('regionAfrica') },
    { value: 'Oceania', label: t('regionOceania') },
  ];
  const riskTypes = ['CONFLICT', 'WEATHER', 'SECURITY', 'VOLCANIC', 'NATURAL_DISASTER', 'TERROR_ALERT'];
  const severities = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];
  const statuses = ['ACTIVE', 'MONITORING', 'CLEARED'];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Globe className="w-5 h-5 text-blue-600" />
          <h2 className="font-semibold text-gray-900">{t('riskZoneMonitor')}</h2>
          {activeCount > 0 && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-red-100 text-red-700 text-xs font-bold rounded-full">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-red-500"></span>
              </span>
              {activeCount} {t('active')}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <RefreshCw className="w-3 h-3" />
          {lastRefresh.toLocaleTimeString()}
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap gap-2 items-center">
        <Filter className="w-4 h-4 text-gray-400" />
        <select
          value={filters.status}
          onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}
          className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
        >
          <option value="">{t('allStatus')}</option>
          {statuses.map((s) => <option key={s} value={s}>{statusConfig[s]?.label || s}</option>)}
        </select>
        <select
          value={filters.severity}
          onChange={(e) => setFilters((f) => ({ ...f, severity: e.target.value }))}
          className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
        >
          <option value="">{t('allSeverity')}</option>
          {severities.map((s) => <option key={s} value={s}>{severityConfig[s]?.label || s}</option>)}
        </select>
        <select
          value={filters.risk_type}
          onChange={(e) => setFilters((f) => ({ ...f, risk_type: e.target.value }))}
          className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
        >
          <option value="">{t('allTypes')}</option>
          {riskTypes.map((rt) => <option key={rt} value={rt}>{riskTypeConfig[rt]?.label || rt}</option>)}
        </select>
        <select
          value={filters.region}
          onChange={(e) => setFilters((f) => ({ ...f, region: e.target.value }))}
          className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white text-gray-700 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
        >
          <option value="">{t('allRegions')}</option>
          {regions.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>
        <button
          onClick={fetchZones}
          className="ml-auto flex items-center gap-1 px-2.5 py-1.5 text-xs bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
        >
          <RefreshCw className="w-3 h-3" />
          {t('reload')}
        </button>
      </div>

      {/* Main Content Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Zone Cards */}
        <div className="lg:col-span-3">
          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <div key={i} className="bg-gray-100 rounded-xl h-36 animate-pulse"></div>
              ))}
            </div>
          ) : error ? (
            <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-center">
              <AlertTriangle className="w-8 h-8 text-red-400 mx-auto mb-2" />
              <p className="text-sm text-red-700 font-medium">{error}</p>
              <button onClick={fetchZones} className="mt-3 px-4 py-1.5 bg-red-100 hover:bg-red-200 text-red-700 text-xs rounded-lg transition-colors">
                {t('tryAgain')}
              </button>
            </div>
          ) : zones.length === 0 ? (
            <div className="bg-green-50 border border-green-200 rounded-xl p-6 text-center">
              <div className="text-4xl mb-2">✓</div>
              <p className="text-sm text-green-700 font-medium">{t('allRoutesClear')}</p>
              <p className="text-xs text-green-600 mt-1">{t('noActiveZonesDesc')}</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {zones.map((zone) => (
                <RiskZoneCard
                  key={zone.zone_id}
                  zone={zone}
                  onViewDetails={onZoneSelect}
                  onSimulate={handleSimulate}
                />
              ))}
            </div>
          )}
        </div>

        {/* Alert Feed */}
        <div className="lg:col-span-2">
          <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 bg-gray-50">
              <div className="flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-500" />
                <h3 className="font-semibold text-sm text-gray-800">{t('liveAlerts')}</h3>
                {unreadCount > 0 && (
                  <span className="inline-flex items-center justify-center w-5 h-5 bg-blue-500 text-white text-xs font-bold rounded-full">
                    {unreadCount}
                  </span>
                )}
              </div>
              {unreadCount > 0 && (
                <button
                  onClick={handleMarkAllRead}
                  className="text-xs text-blue-600 hover:text-blue-800 font-medium"
                >
                  {t('markAllRead')}
                </button>
              )}
            </div>

            <div className="divide-y divide-gray-50 max-h-[500px] overflow-y-auto">
              {loadingAlerts ? (
                <div className="p-4 space-y-2">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="bg-gray-50 rounded-lg h-16 animate-pulse"></div>
                  ))}
                </div>
              ) : alerts.length === 0 ? (
                <div className="p-6 text-center">
                  <div className="text-3xl mb-2">✓</div>
                  <p className="text-xs text-gray-500">{t('noActiveAlerts')}</p>
                  <p className="text-xs text-gray-400 mt-1">{t('allRoutesClear')}</p>
                </div>
              ) : (
                alerts.map((alert) => (
                  <AlertItem
                    key={alert.alert_id}
                    alert={alert}
                    onMarkRead={handleMarkAlertRead}
                  />
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default RiskZonePanel;
