import { useState, useEffect, useCallback } from 'react';
import { Globe, AlertTriangle, Plane, Bell, RefreshCw, Zap, Radio, Plus, TrendingUp, ArrowLeft } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';
import { RiskZonePanel } from '../components/RiskZonePanel';
import { zoneApi, statsApi, severityConfig, riskTypeConfig } from '../services/zoneApi';
import {
  PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend
} from 'recharts';

function StatCard({ icon: Icon, label, value, subLabel, color, bgColor }) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4 hover:shadow-md transition-shadow">
      <div className="flex items-center gap-3">
        <div className={`p-2.5 rounded-lg ${bgColor}`}>
          <Icon className="w-5 h-5" style={{ color }} />
        </div>
        <div>
          <div className="flex items-baseline gap-1">
            <span className="text-2xl font-bold text-gray-900">{value ?? '—'}</span>
            {subLabel && <span className="text-xs text-gray-400">{subLabel}</span>}
          </div>
          <p className="text-xs text-gray-500 font-medium">{label}</p>
        </div>
      </div>
    </div>
  );
}

function AddZoneModal({ isOpen, onClose, onAdd }) {
  const { t } = useLanguage();
  const [form, setForm] = useState({
    zone_id: '',
    name: '',
    region: 'Asia',
    country_codes: '',
    risk_type: 'CONFLICT',
    severity: 'MEDIUM',
    status: 'ACTIVE',
    description: '',
    affected_airports: '',
    flight_route_impact_percent: 30,
    source: 'Nhập tay',
    color_code: '#F97316',
  });

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    onAdd({
      ...form,
      country_codes: form.country_codes.split(',').map((c) => c.trim()).filter(Boolean),
      affected_airports: form.affected_airports.split(',').map((a) => a.trim()).filter(Boolean),
    });
    setForm({
      zone_id: '',
      name: '',
      region: 'Asia',
      country_codes: '',
      risk_type: 'CONFLICT',
      severity: 'MEDIUM',
      status: 'ACTIVE',
      description: '',
      affected_airports: '',
      flight_route_impact_percent: 30,
      source: 'Nhập tay',
      color_code: '#F97316',
    });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div className="p-6 border-b border-gray-100">
          <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2">
            <Plus className="w-5 h-5 text-blue-600" />
            {t('addNewRiskZone')}
          </h2>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('zoneId')}</label>
              <input
                required
                value={form.zone_id}
                onChange={(e) => setForm((f) => ({ ...f, zone_id: e.target.value }))}
                placeholder="zone_xxx"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('region')}</label>
              <select
                value={form.region}
                onChange={(e) => setForm((f) => ({ ...f, region: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              >
                {['Europe', 'Asia', 'Middle East', 'Americas', 'Africa', 'Oceania'].map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">{t('zoneName')}</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              placeholder="VD: Vùng Xung Đột Ukraine"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">{t('description')}</label>
            <textarea
              required
              value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Mô tả chi tiết về vùng rủi ro..."
              rows={3}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none resize-none"
            />
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('riskType')}</label>
              <select
                value={form.risk_type}
                onChange={(e) => setForm((f) => ({ ...f, risk_type: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              >
                {Object.keys(riskTypeConfig).map((t) => (
                  <option key={t} value={t}>{riskTypeConfig[t].label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('severity')}</label>
              <select
                value={form.severity}
                onChange={(e) => setForm((f) => ({ ...f, severity: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              >
                {Object.keys(severityConfig).map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('status')}</label>
              <select
                value={form.status}
                onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              >
                {['ACTIVE', 'MONITORING', 'CLEARED'].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('countryCodes')}</label>
              <input
                value={form.country_codes}
                onChange={(e) => setForm((f) => ({ ...f, country_codes: e.target.value }))}
                placeholder="UA, RU"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">{t('affectedAirportsLabel')}</label>
              <input
                value={form.affected_airports}
                onChange={(e) => setForm((f) => ({ ...f, affected_airports: e.target.value }))}
                placeholder="KBP, IEV"
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">{t('impactPercent')}: {form.flight_route_impact_percent}%</label>
            <input
              type="range"
              min="0"
              max="100"
              value={form.flight_route_impact_percent}
              onChange={(e) => setForm((f) => ({ ...f, flight_route_impact_percent: parseInt(e.target.value) }))}
              className="w-full accent-blue-600"
            />
          </div>
          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
            >
              {t('cancel')}
            </button>
            <button
              type="submit"
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors"
            >
              {t('addZone')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function ZoneMonitorPage() {
  const { t } = useLanguage();
  const [stats, setStats] = useState(null);
  const [seeding, setSeeding] = useState(false);
  const [seedingMsg, setSeedingMsg] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [lastUpdate, setLastUpdate] = useState(new Date());
  const [zoneHistory, setZoneHistory] = useState([]);

  const fetchStats = useCallback(async () => {
    try {
      const data = await statsApi.getZoneStatistics();
      setStats(data);
      setLastUpdate(new Date());
    } catch (err) {
      console.error('Lỗi khi tải thống kê:', err);
    }
  }, []);

  useEffect(() => {
    fetchStats();
  }, [fetchStats]);

  const handleSeedData = async () => {
    setSeeding(true);
    setSeedingMsg('Đang tạo dữ liệu test...');
    try {
      const result = await zoneApi.seedTestData();
      setSeedingMsg(`✅ Đã tạo: ${result.zones_created} vùng, ${result.flights_created} chuyến bay, ${result.alerts_generated} cảnh báo`);
      await fetchStats();
      setTimeout(() => {
        setSeedingMsg('');
        setSeeding(false);
      }, 4000);
    } catch (err) {
      setSeedingMsg('❌ Lỗi: ' + (err.response?.data?.detail || err.message));
      setSeeding(false);
    }
  };

  const handleSimulateUpdate = async () => {
    try {
      const result = await zoneApi.simulateUpdate();
      if (result) {
        const updatedZone = result.zone;
        setZoneHistory((prev) => [
          {
            time: new Date().toLocaleTimeString(),
            zone: updatedZone.name,
            action: `Cập nhật thành ${updatedZone.status} / ${updatedZone.severity}`,
          },
          ...prev.slice(0, 9),
        ]);
        await fetchStats();
      }
    } catch (err) {
      console.error('Loi simulate update:', err);
    }
  };

  const handleAddZone = async (zoneData) => {
    try {
      await zoneApi.createZone(zoneData);
      await fetchStats();
    } catch (err) {
      console.error('Loi khi them zone:', err);
      alert('Loi khi them vung: ' + (err.response?.data?.detail || err.message));
    }
  };

  // Prepare chart data
  const severityData = stats
    ? Object.entries(stats.zones_by_severity || {}).map(([name, value]) => ({
        name,
        value,
        fill: severityConfig[name]?.color || '#94a3b8',
      }))
    : [];

  const riskTypeData = stats
    ? Object.entries(stats.zones_by_risk_type || {}).map(([name, value]) => ({
        name: riskTypeConfig[name]?.label || name,
        value,
        fill: riskTypeConfig[name]?.color || '#94a3b8',
      }))
    : [];

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-sky-50">
      {/* Header */}
      <header className="bg-gradient-to-r from-blue-900 via-blue-800 to-sky-800 text-white shadow-lg">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="bg-sky-500 p-2.5 rounded-xl shadow-lg">
                <Globe className="w-7 h-7" />
              </div>
              <div>
                <h1 className="text-2xl font-bold tracking-tight">{t('zoneMonitorTitle')}</h1>
                <p className="text-blue-200 text-xs mt-0.5">
                  {t('zoneMonitorSubtitle')}: {lastUpdate.toLocaleTimeString()}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1 px-3 py-1.5 bg-red-500 rounded-full text-xs font-bold animate-pulse">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-white"></span>
                </span>
                LIVE
              </div>
              <Link
                to="/"
                className="bg-blue-800 hover:bg-blue-900 p-2 rounded-lg transition-colors"
              >
                <ArrowLeft className="w-6 h-6" />
              </Link>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
        {/* Stats Row */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <StatCard
            icon={Globe}
            label={t('totalZones')}
            value={stats?.total_zones}
            color="#6366F1"
            bgColor="bg-indigo-100"
          />
          <StatCard
            icon={AlertTriangle}
            label={t('activeRisks')}
            value={stats?.active_zones}
            color="#EF4444"
            bgColor="bg-red-100"
          />
          <StatCard
            icon={Plane}
            label={t('flightsAtRisk')}
            value={stats?.affected_flights_count}
            color="#F97316"
            bgColor="bg-orange-100"
          />
          <StatCard
            icon={Bell}
            label={t('unreadAlerts')}
            value={stats?.unread_alerts}
            color="#3B82F6"
            bgColor="bg-blue-100"
          />
        </div>

        {/* Charts + Quick Actions */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Charts */}
          <div className="lg:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
              <h3 className="font-semibold text-sm text-gray-800 mb-3 flex items-center gap-2">
                <TrendingUp className="w-4 h-4 text-blue-500" />
                {t('zonesBySeverity')}
              </h3>
              {severityData.length > 0 ? (
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart data={severityData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis type="number" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                    <YAxis dataKey="name" type="category" tick={{ fontSize: 11, fill: '#64748b' }} width={70} />
                    <Tooltip formatter={(value) => [value, 'Vùng']} />
                    <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                      {severityData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-[180px] flex items-center justify-center text-sm text-gray-400">
                  {t('noData')}
                </div>
              )}
            </div>

            <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
              <h3 className="font-semibold text-sm text-gray-800 mb-3 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-orange-500" />
                {t('zonesByRiskType')}
              </h3>
              {riskTypeData.length > 0 ? (
                <ResponsiveContainer width="100%" height={180}>
                  <PieChart>
                    <Pie
                      data={riskTypeData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      outerRadius={65}
                      innerRadius={35}
                      paddingAngle={3}
                    >
                      {riskTypeData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.fill} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(value) => [value, 'Vùng']} />
                    <Legend iconSize={8} wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-[180px] flex items-center justify-center text-sm text-gray-400">
                  {t('noData')}
                </div>
              )}
            </div>
          </div>

          {/* Quick Actions */}
          <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
            <h3 className="font-semibold text-sm text-gray-800 mb-4 flex items-center gap-2">
              <Zap className="w-4 h-4 text-amber-500" />
              {t('quickActions')}
            </h3>
            <div className="space-y-3">
              <button
                onClick={handleSeedData}
                disabled={seeding}
                className="w-full flex items-center gap-3 px-4 py-3 bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 text-white rounded-xl text-sm font-medium transition-all shadow-sm disabled:opacity-60"
              >
                <Radio className="w-4 h-4" />
                {seeding ? t('processing') : t('seedTestData')}
              </button>
              {seedingMsg && (
                <div className={`text-xs p-3 rounded-lg ${seedingMsg.includes('✅') ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
                  {seedingMsg}
                </div>
              )}

              <button
                onClick={handleSimulateUpdate}
                className="w-full flex items-center gap-3 px-4 py-3 bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-600 hover:to-orange-600 text-white rounded-xl text-sm font-medium transition-all shadow-sm"
              >
                <RefreshCw className="w-4 h-4" />
                {t('simulateUpdate')}
              </button>

              <button
                onClick={() => setShowAddModal(true)}
                className="w-full flex items-center gap-3 px-4 py-3 bg-gradient-to-r from-green-600 to-emerald-600 hover:from-green-700 hover:to-emerald-700 text-white rounded-xl text-sm font-medium transition-all shadow-sm"
              >
                <Plus className="w-4 h-4" />
                {t('addNewZone')}
              </button>

              <button
                onClick={fetchStats}
                className="w-full flex items-center gap-3 px-4 py-3 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-xl text-sm font-medium transition-all"
              >
                <RefreshCw className="w-4 h-4" />
                {t('refreshStats')}
              </button>
            </div>

            {/* Zone Update History */}
            {zoneHistory.length > 0 && (
              <div className="mt-5 pt-4 border-t border-gray-100">
                <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">{t('recentUpdates')}</h4>
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {zoneHistory.map((item, i) => (
                    <div key={i} className="text-xs p-2 bg-blue-50 rounded-lg">
                      <span className="text-gray-400">{item.time}</span>
                      <span className="text-gray-700 font-medium mx-1">-</span>
                      <span className="text-gray-700">{item.zone}</span>
                      <br />
                      <span className="text-blue-600">{item.action}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Zone Monitor Panel */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
          <RiskZonePanel autoRefresh={true} refreshInterval={30000} />
        </div>
      </main>

      {/* Add Zone Modal */}
      <AddZoneModal
        isOpen={showAddModal}
        onClose={() => setShowAddModal(false)}
        onAdd={handleAddZone}
      />
    </div>
  );
}

export default ZoneMonitorPage;
