/* Biểu đồ trang Thống kê thị trường (Chart.js). Dữ liệu nằm trong thẻ #stats-chart-data. */
(function () {
    'use strict';

    var filter = document.querySelector('[data-stats-filter]');
    if (filter) {
        filter.querySelectorAll('select').forEach(function (select) {
            select.addEventListener('change', function () { filter.submit(); });
        });
    }

    var source = document.getElementById('stats-chart-data');
    if (!source || typeof Chart === 'undefined') {
        return;
    }
    var data = JSON.parse(source.textContent);
    var primary = '#2563eb';
    var palette = ['#2563eb', '#0ea5e9', '#14b8a6', '#f59e0b', '#8b5cf6', '#ef4444', '#64748b'];
    var number = new Intl.NumberFormat('vi-VN');

    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = '#475569';

    function tick(value) {
        return number.format(value);
    }

    function rows(key) {
        return data[key] || [];
    }

    function barChart(canvas, key, horizontal) {
        var items = rows(key);
        var options = {
            indexAxis: horizontal ? 'y' : 'x',
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { label: function (context) { return number.format(context.raw) + ' tin'; } } }
            },
            scales: {
                x: { grid: { display: !horizontal }, ticks: horizontal ? { precision: 0, callback: tick } : {} },
                y: { grid: { display: !horizontal }, ticks: horizontal ? { autoSkip: false } : { precision: 0, callback: tick } }
            }
        };
        if (key === 'categories') {
            options.onClick = function (event, elements) {
                if (elements.length) {
                    window.location.href = window.PORTAL_JOB_LIST_URL + '?category=' + encodeURIComponent(items[elements[0].index][2]);
                }
            };
            options.onHover = function (event, elements) {
                event.native.target.style.cursor = elements.length ? 'pointer' : 'default';
            };
        }
        return new Chart(canvas, {
            type: 'bar',
            data: {
                labels: items.map(function (item) { return item[0]; }),
                datasets: [{ data: items.map(function (item) { return item[1]; }), backgroundColor: primary, borderRadius: 6, maxBarThickness: 28 }]
            },
            options: options
        });
    }

    function doughnut(canvas, key) {
        var items = rows(key);
        var total = items.reduce(function (sum, item) { return sum + item[1]; }, 0);
        return new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels: items.map(function (item) { return item[0]; }),
                datasets: [{ data: items.map(function (item) { return item[1]; }), backgroundColor: palette, borderWidth: 2 }]
            },
            options: {
                maintainAspectRatio: false,
                cutout: '58%',
                plugins: {
                    legend: { position: 'bottom', labels: { boxWidth: 12, padding: 10 } },
                    tooltip: {
                        callbacks: {
                            label: function (context) {
                                return context.label + ': ' + number.format(context.raw) + ' tin (' + Math.round(100 * context.raw / total) + '%)';
                            }
                        }
                    }
                }
            }
        });
    }

    function drawAll() {
        document.querySelectorAll('canvas[data-chart]').forEach(function (canvas) {
            var key = canvas.getAttribute('data-chart');
            if (canvas.getAttribute('data-chart-type') === 'doughnut') {
                doughnut(canvas, key);
            } else {
                barChart(canvas, key, key !== 'salaryBuckets');
            }
        });
    }

    // Đợi web font tải xong mới vẽ: Chart.js đo độ rộng nhãn lúc vẽ, đo bằng font dự phòng thì nhãn dài bị cắt.
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(drawAll);
    } else {
        drawAll();
    }
}());
