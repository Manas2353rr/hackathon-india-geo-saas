import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  RadialBarChart, RadialBar, Legend,
} from 'recharts';
import { apiClient } from '../services/api';
import { ScoringRequest, ScoringResponse, RBIZoneType } from '../types';

function RBIZoneBadge({ zone }: { zone: RBIZoneType }) {
  const colors: Record<RBIZoneType, string> = {
    rural: 'bg-green-100 text-green-800',
    'semi-urban': 'bg-yellow-100 text-yellow-800',
    urban: 'bg-blue-100 text-blue-800',
    metro: 'bg-purple-100 text-purple-800',
  };

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${colors[zone]}`}>
      {zone.replace('-', ' ')}
    </span>
  );
}

function MetricCard({ label, value, subtitle }: { label: string; value: string | number; subtitle?: string }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 card-hover">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</p>
      <p className="text-2xl font-bold text-gray-900 mt-2">{value}</p>
      {subtitle && <p className="text-xs text-gray-400 mt-1">{subtitle}</p>}
    </div>
  );
}

export default function FinancialInclusion({ isDark: _isDark }: { isDark?: boolean }) {
  const [form, setForm] = useState<ScoringRequest>({
    district: '',
    state: '',
    include_pmjdy: true,
    include_unbanked_zones: true,
    unbanked_threshold: 0.5,
  });

  const mutation = useMutation({
    mutationFn: (request: ScoringRequest) => apiClient.scoreDistrict(request),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    mutation.mutate(form);
  };

  const result = mutation.data as ScoringResponse | undefined;
  const score = result?.inclusion_score;

  // Chart data for radial score
  const scoreChartData = score ? [
    { name: 'Inclusion Score', value: Math.round(score.score * 100), fill: score.score >= 0.5 ? '#10b981' : '#ef4444' },
    { name: 'PMJDY Coverage', value: Math.round(score.pmjdy_coverage * 100), fill: '#6366f1' },
  ] : [];

  // Chart data for density metrics
  const densityData = score ? [
    { name: 'Branch Density', value: score.branch_density, unit: 'per 100k' },
    { name: 'ATM Density', value: score.atm_density, unit: 'per 100k' },
  ] : [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-gray-900">Financial Inclusion Dashboard</h2>
        <p className="mt-1 text-sm text-gray-500">
          Analyze district-level financial inclusion scores, PMJDY coverage, and identify unbanked zones.
        </p>
      </div>

      {/* Input Form */}
      <form onSubmit={handleSubmit} className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          <div>
            <label htmlFor="fin-district" className="block text-sm font-medium text-gray-700 mb-1.5">
              District *
            </label>
            <input
              id="fin-district"
              type="text"
              required
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              placeholder="e.g., Chamba"
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            />
          </div>
          <div>
            <label htmlFor="fin-state" className="block text-sm font-medium text-gray-700 mb-1.5">
              State *
            </label>
            <input
              id="fin-state"
              type="text"
              required
              value={form.state}
              onChange={(e) => setForm({ ...form, state: e.target.value })}
              placeholder="e.g., Himachal Pradesh"
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={mutation.isPending}
              className="w-full inline-flex justify-center items-center px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg shadow-sm transition-all duration-200 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2"
            >
              {mutation.isPending ? 'Scoring...' : 'Score District'}
            </button>
          </div>
        </div>
      </form>

      {/* Error */}
      {mutation.isError && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-start gap-3">
          <svg className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
          </svg>
          <p className="text-sm text-red-800">
            {(mutation.error as { message?: string })?.message || 'Failed to score district.'}
          </p>
        </div>
      )}

      {/* Results */}
      {score && (
        <div className="space-y-6">
          {/* Metric Cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <MetricCard
              label="Inclusion Score"
              value={`${Math.round(score.score * 100)}%`}
              subtitle={score.recommended_for_expansion ? '⚠️ Needs expansion' : '✅ Adequately served'}
            />
            <MetricCard
              label="PMJDY Coverage"
              value={`${Math.round(score.pmjdy_coverage * 100)}%`}
              subtitle="Account penetration"
            />
            <MetricCard
              label="Unbanked Population"
              value={score.unbanked_population_estimate.toLocaleString()}
              subtitle="Estimated count"
            />
            <MetricCard
              label="Branch Density"
              value={score.branch_density.toFixed(1)}
              subtitle="Per 100k population"
            />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Radial Score Chart */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">Score Overview</h3>
              <ResponsiveContainer width="100%" height={250}>
                <RadialBarChart
                  cx="50%"
                  cy="50%"
                  innerRadius="30%"
                  outerRadius="90%"
                  data={scoreChartData}
                  startAngle={180}
                  endAngle={0}
                >
                  <RadialBar dataKey="value" cornerRadius={5} />
                  <Legend iconSize={10} layout="horizontal" verticalAlign="bottom" />
                  <Tooltip />
                </RadialBarChart>
              </ResponsiveContainer>
            </div>

            {/* Density Bar Chart */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">Infrastructure Density</h3>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={densityData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="value" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Priority Sector Flags */}
          {score.priority_sector_flags.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-3">RBI Priority Sector Flags</h3>
              <div className="flex flex-wrap gap-2">
                {score.priority_sector_flags.map((flag, idx) => (
                  <span key={idx} className="inline-flex items-center px-3 py-1.5 rounded-lg text-xs font-medium bg-orange-50 text-orange-700 border border-orange-200">
                    {flag}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Unbanked Zones */}
          {result?.unbanked_zones && result.unbanked_zones.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">
                Unbanked Zones ({result.unbanked_zones.length})
              </h3>
              <div className="overflow-x-auto rounded-lg border border-gray-100">
                <table className="min-w-full divide-y divide-gray-200">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Sub-district</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Zone</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Score</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Population</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Villages</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Priority</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-100">
                    {result.unbanked_zones.map((zone, idx) => (
                      <tr key={idx} className="hover:bg-gray-50 transition-colors">
                        <td className="px-4 py-3 text-sm text-gray-900">{zone.subdistrict || zone.district}</td>
                        <td className="px-4 py-3 text-sm"><RBIZoneBadge zone={zone.rbi_zone} /></td>
                        <td className="px-4 py-3 text-sm text-gray-700">{Math.round(zone.inclusion_score * 100)}%</td>
                        <td className="px-4 py-3 text-sm text-gray-700">{zone.population_estimate.toLocaleString()}</td>
                        <td className="px-4 py-3 text-sm text-gray-700">{zone.village_count}</td>
                        <td className="px-4 py-3 text-sm">
                          <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                            zone.priority_level === 'high' ? 'bg-red-100 text-red-800' :
                            zone.priority_level === 'medium' ? 'bg-yellow-100 text-yellow-800' :
                            'bg-gray-100 text-gray-800'
                          }`}>
                            {zone.priority_level}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* District Rankings */}
          {result?.district_rankings && result.district_rankings.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">District Rankings</h3>
              <div className="overflow-x-auto rounded-lg border border-gray-100">
                <table className="min-w-full divide-y divide-gray-200">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Rank</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">District</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Score</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Villages</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Unbanked</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Potential</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Zone</th>
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-100">
                    {result.district_rankings.map((ranking) => (
                      <tr key={ranking.rank} className="hover:bg-gray-50 transition-colors">
                        <td className="px-4 py-3 text-sm font-semibold text-gray-900">#{ranking.rank}</td>
                        <td className="px-4 py-3 text-sm text-gray-900">{ranking.district}</td>
                        <td className="px-4 py-3 text-sm text-gray-700">{Math.round(ranking.inclusion_score * 100)}%</td>
                        <td className="px-4 py-3 text-sm text-gray-700">{ranking.village_count}</td>
                        <td className="px-4 py-3 text-sm text-gray-700">{ranking.unbanked_villages}</td>
                        <td className="px-4 py-3 text-sm">
                          <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                            ranking.expansion_potential === 'very_high' ? 'bg-red-100 text-red-800' :
                            ranking.expansion_potential === 'high' ? 'bg-orange-100 text-orange-800' :
                            ranking.expansion_potential === 'medium' ? 'bg-yellow-100 text-yellow-800' :
                            'bg-gray-100 text-gray-800'
                          }`}>
                            {ranking.expansion_potential.replace('_', ' ')}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-sm"><RBIZoneBadge zone={ranking.rbi_zone} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
