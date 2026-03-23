import axios from 'axios';

const API_BASE = 'http://localhost:8000';

const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    console.error('Loi API:', error.response?.data || error.message);
    return Promise.reject(error);
  }
);

// ============================================================================
// RISK ZONES API
// ============================================================================

export const zoneApi = {
  // Tao du lieu test
  seedTestData: async () => {
    const response = await apiClient.post('/api/zones/seed-test-data');
    return response.data;
  },

  // Tao vung rui ro moi
  createZone: async (zoneData) => {
    const response = await apiClient.post('/api/risk-zones', zoneData);
    return response.data;
  },

  // Lay tat ca vung rui ro voi bo loc
  getZones: async ({ status, risk_type, severity, region, sort_by, order, page, limit } = {}) => {
    const params = {};
    if (status) params.status = status;
    if (risk_type) params.risk_type = risk_type;
    if (severity) params.severity = severity;
    if (region) params.region = region;
    if (sort_by) params.sort_by = sort_by;
    if (order) params.order = order;
    if (page) params.page = page;
    if (limit) params.limit = limit;

    const response = await apiClient.get('/api/risk-zones', { params });
    return response.data;
  },

  // Lay 1 vung theo zone_id
  getZone: async (zoneId) => {
    const response = await apiClient.get(`/api/risk-zones/${zoneId}`);
    return response.data;
  },

  // Cap nhat vung rui ro
  updateZone: async (zoneId, updateData) => {
    const response = await apiClient.put(`/api/risk-zones/${zoneId}`, updateData);
    return response.data;
  },

  // Xoa vung rui ro
  deleteZone: async (zoneId) => {
    const response = await apiClient.delete(`/api/risk-zones/${zoneId}`);
    return response.data;
  },

  // Lay vung dang hoat dong
  getActiveZones: async () => {
    const response = await apiClient.get('/api/zones/active');
    return response.data;
  },

  // Mo phong cap nhat vung
  simulateUpdate: async () => {
    const zones = await zoneApi.getZones({ limit: 20 });
    if (!zones.zones || zones.zones.length === 0) return null;

    const randomZone = zones.zones[Math.floor(Math.random() * zones.zones.length)];
    const statuses = ['ACTIVE', 'MONITORING', 'CLEARED'];
    const newStatus = statuses[Math.floor(Math.random() * statuses.length)];
    const severities = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];
    const newSeverity = severities[Math.floor(Math.random() * severities.length)];

    return zoneApi.updateZone(randomZone.zone_id, {
      status: newStatus,
      severity: newSeverity,
      description: `[MO PHONG] ${randomZone.description}`,
    });
  },
};

// ============================================================================
// ZONE ALERTS API
// ============================================================================

export const alertApi = {
  // Lay tat ca alerts voi bo loc
  getAlerts: async ({ is_read, severity, flight_id, zone_id, page, limit } = {}) => {
    const params = {};
    if (is_read !== undefined) params.is_read = is_read;
    if (severity) params.severity = severity;
    if (flight_id) params.flight_id = flight_id;
    if (zone_id) params.zone_id = zone_id;
    if (page) params.page = page;
    if (limit) params.limit = limit;

    const response = await apiClient.get('/api/zone-alerts', { params });
    return response.data;
  },

  // Lay 1 alert
  getAlert: async (alertId) => {
    const response = await apiClient.get(`/api/zone-alerts/${alertId}`);
    return response.data;
  },

  // Cap nhat alert (danh dau doc, dong y,...)
  updateAlert: async (alertId, updateData) => {
    const response = await apiClient.put(`/api/zone-alerts/${alertId}`, updateData);
    return response.data;
  },

  // Danh dau nhieu alert da doc
  bulkMarkRead: async (alertIds) => {
    const response = await apiClient.put('/api/zone-alerts/bulk-read', alertIds);
    return response.data;
  },

  // Lay alerts cho 1 chuyen bay
  getAlertsForFlight: async (flightId) => {
    const response = await apiClient.get(`/api/zone-alerts/flight/${flightId}`);
    return response.data;
  },

  // Tao alerts cho 1 chuyen bay
  generateAlertsForFlight: async (flightId) => {
    const response = await apiClient.post(`/api/zone-alerts/generate-for-flight/${flightId}`);
    return response.data;
  },

  // Danh dau tat ca da doc
  markAllRead: async (alertIds) => {
    return alertApi.bulkMarkRead(alertIds);
  },
};

// ============================================================================
// FLIGHT ZONE IMPACT API
// ============================================================================

export const impactApi = {
  // Kiem tra anh huong vung cho 1 chuyen bay
  checkFlightImpact: async (flightId) => {
    const response = await apiClient.post(`/api/flights/check-zone-impact/${flightId}`);
    return response.data;
  },

  // Kiem tra nhieu chuyen bay
  bulkCheckImpact: async (flightIds) => {
    const response = await apiClient.post('/api/flights/check-zone-impact', { flight_ids: flightIds });
    return response.data;
  },
};

// ============================================================================
// ZONE STATISTICS API
// ============================================================================

export const statsApi = {
  getZoneStatistics: async () => {
    const response = await apiClient.get('/api/zones/statistics');
    return response.data;
  },
};

// ============================================================================
// UTILITY HELPERS - CAU HINH HIEN THI
// ============================================================================

export const severityConfig = {
  LOW: { color: '#22C55E', bgColor: 'bg-green-100', textColor: 'text-green-800', borderColor: 'border-green-400', label: 'Thấp' },
  MEDIUM: { color: '#F59E0B', bgColor: 'bg-amber-100', textColor: 'text-amber-800', borderColor: 'border-amber-400', label: 'Trung Bình' },
  HIGH: { color: '#F97316', bgColor: 'bg-orange-100', textColor: 'text-orange-800', borderColor: 'border-orange-400', label: 'Cao' },
  CRITICAL: { color: '#EF4444', bgColor: 'bg-red-100', textColor: 'text-red-800', borderColor: 'border-red-400', label: 'Nghiêm Trọng' },
};

export const riskTypeConfig = {
  CONFLICT: { icon: '', color: '#EF4444', label: 'Xung Đột' },
  NATURAL_DISASTER: { icon: '', color: '#3B82F6', label: 'Thiên Tai' },
  WEATHER: { icon: '', color: '#3B82F6', label: 'Thời Tiết' },
  SECURITY: { icon: '', color: '#F97316', label: 'An Ninh' },
  VOLCANIC: { icon: '', color: '#8B5CF6', label: 'Núi Lửa' },
  TERROR_ALERT: { icon: '', color: '#DC2626', label: 'Khủng Bố' },
};

export const statusConfig = {
  ACTIVE: { color: '#EF4444', label: 'Đang Hoạt Động', bgColor: 'bg-red-100', textColor: 'text-red-800' },
  MONITORING: { color: '#F59E0B', label: 'Đang Giám Sát', bgColor: 'bg-amber-100', textColor: 'text-amber-800' },
  CLEARED: { color: '#22C55E', label: 'Đã Xóa', bgColor: 'bg-green-100', textColor: 'text-green-800' },
};

export const recommendationConfig = {
  REDIRECT: { color: '#F97316', bgColor: 'bg-orange-100', textColor: 'text-orange-800', label: 'Chuyển Hướng' },
  DELAY: { color: '#F59E0B', bgColor: 'bg-amber-100', textColor: 'text-amber-800', label: 'Trễ Chuyến' },
  CANCEL: { color: '#EF4444', bgColor: 'bg-red-100', textColor: 'text-red-800', label: 'Hủy Chuyến' },
  MONITOR: { color: '#3B82F6', bgColor: 'bg-blue-100', textColor: 'text-blue-800', label: 'Theo Dõi' },
  SAFE: { color: '#22C55E', bgColor: 'bg-green-100', textColor: 'text-green-800', label: 'An Toàn' },
};

export const regionConfig = {
  Europe: { color: '#6366F1' },
  Asia: { color: '#EC4899' },
  'Middle East': { color: '#F59E0B' },
  Americas: { color: '#3B82F6' },
  Africa: { color: '#10B981' },
  Oceania: { color: '#8B5CF6' },
};

export default { zoneApi, alertApi, impactApi, statsApi };
