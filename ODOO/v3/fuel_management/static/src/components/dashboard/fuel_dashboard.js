/** @odoo-module **/

import { Component, useState, onWillStart, onMounted, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class FuelDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        
        this.salesChartRef = useRef("salesChart");
        this.fuelPieChartRef = useRef("fuelPieChart");
        
        this.state = useState({
            kpi: {
                total_sales: "$ 0.00",
                total_volume: "0",
                total_costs: "$ 0.00",
                active_shifts: "0"
            },
            recent_settlements: [],
        });

        onWillStart(async () => {
            await this.fetchDashboardData();
        });

        onMounted(() => {
            this.renderCharts();
        });
    }

    async fetchDashboardData() {
        // Fetch KPIs from fuel.meter.reading
        const today = new Date().toISOString().split('T')[0];
        
        const readings = await this.orm.searchRead("fuel.meter.reading", [], ["total_amount", "dispensed_qty", "date", "station_id", "product_id"], { limit: 1000 });
        
        // Simple aggregates (In a real app, this should be done in a python controller/model for performance)
        let totalSales = 0;
        let totalVolume = 0;
        
        const recentTx = [];
        const productCounts = {};
        const dailySales = {};

        for (const r of readings) {
            totalSales += r.total_amount || 0;
            totalVolume += r.dispensed_qty || 0;
            
            const prodName = r.product_id ? r.product_id[1] : "Unknown";
            productCounts[prodName] = (productCounts[prodName] || 0) + (r.total_amount || 0);

            const dateStr = r.date ? r.date.split(' ')[0] : "Unknown";
            dailySales[dateStr] = (dailySales[dateStr] || 0) + (r.total_amount || 0);
        }

        // Active shifts
        const activeShiftsCount = await this.orm.searchCount("fuel.shift", [["state", "=", "open"]]);
        
        // Vendor Prices Landed Costs
        const vendorPrices = await this.orm.searchRead("fuel.vendor.price", [], ["total_landed"]);
        let totalCosts = 0;
        for (const vp of vendorPrices) {
            totalCosts += vp.total_landed || 0;
        }

        // Recent Settlements (Commission Reports)
        const recentSettlements = await this.orm.searchRead("fuel.commission.report", [], 
            ["name", "period_month", "period_year", "station_id", "total_gallons_sold", "amount_due", "state"], 
            { limit: 5, order: "create_date desc" }
        );
        
        const formattedSettlements = recentSettlements.map(r => ({
            id: r.id,
            name: r.name || "Draft",
            period: `${r.period_month}/${r.period_year}`,
            station: r.station_id ? r.station_id[1] : "-",
            gallons: (r.total_gallons_sold || 0).toLocaleString(undefined, {maximumFractionDigits: 0}),
            amount_due: "$ " + (r.amount_due || 0).toFixed(2),
            state: r.state === 'done' ? 'Done' : 'Draft',
            stateClass: r.state === 'done' ? 'success' : 'warning'
        }));

        // Active shifts
        const activeShiftsCount = await this.orm.searchCount("fuel.shift", [["state", "=", "open"]]);
        
        // Vendor Prices Landed Costs
        const vendorPrices = await this.orm.searchRead("fuel.vendor.price", [], ["total_landed"]);
        let totalCosts = 0;
        for (const vp of vendorPrices) {
            totalCosts += vp.total_landed || 0;
        }

        this.state.kpi = {
            total_sales: "$ " + totalSales.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2}),
            total_volume: totalVolume.toLocaleString(undefined, {maximumFractionDigits: 0}),
            total_costs: "$ " + totalCosts.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2}),
            active_shifts: activeShiftsCount.toString()
        };
        
        this.state.recent_settlements = formattedSettlements;
        
        // Prepare chart data
        this.chartData = {
            productCounts,
            dailySales
        };
    }

    renderCharts() {
        if (!window.Chart) {
            return; // Chart.js not loaded
        }

        // Sales Trend Chart (Line)
        if (this.salesChartRef.el) {
            const labels = Object.keys(this.chartData.dailySales).sort().slice(-7);
            const data = labels.map(l => this.chartData.dailySales[l]);
            
            new Chart(this.salesChartRef.el, {
                type: 'line',
                data: {
                    labels: labels,
                    datasets: [{
                        label: 'Sales',
                        data: data,
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.2)',
                        borderWidth: 2,
                        tension: 0.4,
                        fill: true
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { 
                            beginAtZero: true, 
                            grid: { color: '#374151' },
                            ticks: { color: '#9ca3af' }
                        },
                        x: { 
                            grid: { display: false },
                            ticks: { color: '#9ca3af' }
                        }
                    },
                    plugins: {
                        legend: { display: false }
                    }
                }
            });
        }

        // Top Selling Fuel Chart (Doughnut)
        if (this.fuelPieChartRef.el) {
            const labels = Object.keys(this.chartData.productCounts);
            const data = labels.map(l => this.chartData.productCounts[l]);
            
            new Chart(this.fuelPieChartRef.el, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        data: data,
                        backgroundColor: ['#10b981', '#3b82f6', '#f59e0b', '#ef4444'],
                        borderWidth: 0,
                        hoverOffset: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { color: '#d1d5db', padding: 20 }
                        }
                    },
                    cutout: '70%'
                }
            });
        }
    }

    openShiftSalesPivot() {
        this.action.doAction('fuel_management.action_fuel_shift_sales_dashboard');
    }

    openSettlementsTree() {
        this.action.doAction('fuel_management.action_fuel_commission_report');
    }
}

FuelDashboard.template = "fuel_management.FuelDashboard";
registry.category("actions").add("fuel_dashboard", FuelDashboard);
