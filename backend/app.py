import os
from flask import Flask, request, jsonify, session
from flask_cors import CORS
from functools import wraps
import psycopg2
from psycopg2.extras import RealDictCursor
from urllib.parse import urlparse
import csv
import io

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change-me-in-production')

ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')
DATABASE_URL = os.environ.get('DATABASE_URL', '')

# Allow CORS from Vercel frontend
CORS(app, origins=[
    os.environ.get('FRONTEND_URL', '*'),
    'http://localhost:3000',
    'http://127.0.0.1:5500',
], supports_credentials=True)


# ── DATABASE ────────────────────────────────────────────────
def get_db():
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS operators (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS op_numbers (
            id SERIAL PRIMARY KEY,
            number TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS projects (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS shifts (
            id SERIAL PRIMARY KEY,
            operator TEXT NOT NULL,
            number TEXT NOT NULL,
            project TEXT NOT NULL,
            date DATE NOT NULL,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(number, date)
        );
        CREATE TABLE IF NOT EXISTS call_records (
            id SERIAL PRIMARY KEY,
            number TEXT NOT NULL,
            date DATE NOT NULL,
            total_calls INTEGER DEFAULT 0,
            passed_forms INTEGER DEFAULT 0,
            refusals INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(number, date)
        );
    ''')

    # Seed defaults if empty
    cur.execute('SELECT COUNT(*) as c FROM operators')
    if cur.fetchone()['c'] == 0:
        for name in ['Анвар Каримов', 'Нилуфар Юсупова', 'Бобур Рашидов', 'Дилноза Алиева', 'Сардор Турсунов']:
            cur.execute('INSERT INTO operators (name) VALUES (%s) ON CONFLICT DO NOTHING', (name,))
        for num in ['101', '102', '103', '104', '105']:
            cur.execute('INSERT INTO op_numbers (number) VALUES (%s) ON CONFLICT DO NOTHING', (num,))
        for proj in ['Проект Альфа', 'Проект Бета', 'Проект Гамма']:
            cur.execute('INSERT INTO projects (name) VALUES (%s) ON CONFLICT DO NOTHING', (proj,))

    conn.commit()
    cur.close()
    conn.close()


# ── BONUS ────────────────────────────────────────────────────
def calc_bonus(passed):
    p = int(passed or 0)
    if p == 0: return 0
    if p <= 34: return p * 400
    if p <= 49: return p * 700
    return p * 1000


# ── AUTH DECORATOR ────────────────────────────────────────────
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('is_admin'):
            return jsonify({'error': 'Unauthorized'}), 401
        return f(*args, **kwargs)
    return decorated


# ── AUTH ROUTES ──────────────────────────────────────────────
@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    if data.get('password') == ADMIN_PASSWORD:
        session['is_admin'] = True
        return jsonify({'ok': True})
    return jsonify({'error': 'Неверный пароль'}), 401

@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'ok': True})

@app.route('/api/auth/check')
def auth_check():
    return jsonify({'is_admin': bool(session.get('is_admin'))})


# ── PUBLIC ROUTES ─────────────────────────────────────────────
@app.route('/api/config')
def get_config():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('SELECT name FROM operators ORDER BY name')
    operators = [r['name'] for r in cur.fetchall()]
    cur.execute('SELECT number FROM op_numbers ORDER BY number')
    numbers = [r['number'] for r in cur.fetchall()]
    cur.execute('SELECT name FROM projects ORDER BY name')
    projects = [r['name'] for r in cur.fetchall()]
    cur.close()
    conn.close()
    return jsonify({'operators': operators, 'numbers': numbers, 'projects': projects})

@app.route('/api/shifts', methods=['GET'])
def get_shifts():
    date = request.args.get('date')
    conn = get_db()
    cur = conn.cursor()
    if date:
        cur.execute('SELECT * FROM shifts WHERE date = %s ORDER BY created_at DESC', (date,))
    else:
        cur.execute('SELECT * FROM shifts ORDER BY created_at DESC')
    shifts = [dict(r) for r in cur.fetchall()]
    for s in shifts:
        if s.get('date'): s['date'] = str(s['date'])
        if s.get('created_at'): s['created_at'] = str(s['created_at'])
    cur.close()
    conn.close()
    return jsonify(shifts)

@app.route('/api/shifts', methods=['POST'])
def start_shift():
    data = request.get_json()
    operator = data.get('operator')
    number = data.get('number')
    project = data.get('project')
    date = data.get('date')
    if not all([operator, number, project, date]):
        return jsonify({'error': 'Заполните все поля'}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            'INSERT INTO shifts (operator, number, project, date) VALUES (%s,%s,%s,%s)',
            (operator, number, project, date)
        )
        conn.commit()
        return jsonify({'ok': True})
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return jsonify({'error': f'Номер {number} уже занят на {date}'}), 409
    finally:
        cur.close()
        conn.close()


# ── ADMIN ROUTES ──────────────────────────────────────────────
@app.route('/api/shifts/<int:shift_id>', methods=['DELETE'])
@admin_required
def delete_shift(shift_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM shifts WHERE id = %s', (shift_id,))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/calls', methods=['GET'])
@admin_required
def get_calls():
    date_from = request.args.get('date_from')
    date_to = request.args.get('date_to')
    project = request.args.get('project')
    conn = get_db()
    cur = conn.cursor()
    query = '''
        SELECT cr.*, s.operator, s.project
        FROM call_records cr
        LEFT JOIN shifts s ON cr.number = s.number AND cr.date = s.date
        WHERE 1=1
    '''
    params = []
    if date_from: query += ' AND cr.date >= %s'; params.append(date_from)
    if date_to:   query += ' AND cr.date <= %s'; params.append(date_to)
    if project:   query += ' AND s.project = %s'; params.append(project)
    query += ' ORDER BY cr.date DESC, cr.id DESC'
    cur.execute(query, params)
    records = []
    for r in cur.fetchall():
        rec = dict(r)
        if rec.get('date'): rec['date'] = str(rec['date'])
        if rec.get('created_at'): rec['created_at'] = str(rec['created_at'])
        if rec.get('updated_at'): rec['updated_at'] = str(rec['updated_at'])
        rec['bonus'] = calc_bonus(rec.get('passed_forms', 0))
        records.append(rec)
    cur.close()
    conn.close()
    return jsonify(records)

@app.route('/api/calls', methods=['POST'])
@admin_required
def upsert_call():
    data = request.get_json()
    number = data.get('number')
    date = data.get('date')
    if not number or not date:
        return jsonify({'error': 'number and date required'}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO call_records (number, date, total_calls, passed_forms, refusals, updated_at)
        VALUES (%s, %s, %s, %s, %s, NOW())
        ON CONFLICT (number, date) DO UPDATE SET
            total_calls = EXCLUDED.total_calls,
            passed_forms = EXCLUDED.passed_forms,
            refusals = EXCLUDED.refusals,
            updated_at = NOW()
    ''', (number, date, data.get('total_calls', 0), data.get('passed_forms', 0), data.get('refusals', 0)))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/calls/<int:call_id>', methods=['DELETE'])
@admin_required
def delete_call(call_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM call_records WHERE id = %s', (call_id,))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/dashboard')
@admin_required
def dashboard():
    date = request.args.get('date') or str(datetime.now().date())
    project = request.args.get('project')
    month = date[:7]
    conn = get_db()
    cur = conn.cursor()

    def fetch_records(period_filter, period_val):
        q = f'''
            SELECT cr.*, s.operator, s.project
            FROM call_records cr
            LEFT JOIN shifts s ON cr.number = s.number AND cr.date = s.date
            WHERE {period_filter}
        '''
        params = [period_val]
        if project:
            q += ' AND s.project = %s'
            params.append(project)
        cur.execute(q, params)
        return [dict(r) for r in cur.fetchall()]

    day_records = fetch_records('cr.date = %s', date)
    month_records = fetch_records("TO_CHAR(cr.date,'YYYY-MM') = %s", month)

    def aggregate(records):
        op_map = {}
        for r in records:
            op = r.get('operator') or '—'
            if op not in op_map:
                op_map[op] = {'operator': op, 'total_calls': 0, 'passed_forms': 0, 'refusals': 0, 'days': set()}
            op_map[op]['total_calls'] += r.get('total_calls', 0)
            op_map[op]['passed_forms'] += r.get('passed_forms', 0)
            op_map[op]['refusals'] += r.get('refusals', 0)
            op_map[op]['days'].add(str(r.get('date', '')))
        result = []
        for op in op_map.values():
            p = op['passed_forms']
            t = op['total_calls']
            result.append({
                'operator': op['operator'],
                'total_calls': t,
                'passed_forms': p,
                'refusals': op['refusals'],
                'days': len(op['days']),
                'bonus': calc_bonus(p),
                'conversion': round(p / t * 100) if t > 0 else 0
            })
        return sorted(result, key=lambda x: -x['passed_forms'])

    day_agg = aggregate(day_records)
    tc = sum(r.get('total_calls', 0) for r in day_records)
    pf = sum(r.get('passed_forms', 0) for r in day_records)
    rf = sum(r.get('refusals', 0) for r in day_records)
    tb = sum(calc_bonus(r.get('passed_forms', 0)) for r in day_records)
    active = len(set(r.get('operator') for r in day_records if r.get('operator')))

    cur.close()
    conn.close()
    return jsonify({
        'day': {
            'summary': {
                'total_calls': tc, 'passed_forms': pf, 'refusals': rf,
                'total_bonus': tb, 'active_operators': active,
                'conversion': round(pf / tc * 100) if tc > 0 else 0
            },
            'ranking': day_agg
        },
        'month': {'ranking': aggregate(month_records)}
    })


# ── SETTINGS ──────────────────────────────────────────────────
@app.route('/api/settings/operators', methods=['POST'])
@admin_required
def add_operator():
    name = request.get_json().get('name', '').strip()
    if not name: return jsonify({'error': 'empty'}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO operators (name) VALUES (%s)', (name,))
        conn.commit()
        return jsonify({'ok': True})
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return jsonify({'error': 'Уже существует'}), 409
    finally:
        cur.close(); conn.close()

@app.route('/api/settings/operators/<name>', methods=['DELETE'])
@admin_required
def delete_operator(name):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM operators WHERE name = %s', (name,))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/settings/numbers', methods=['POST'])
@admin_required
def add_number():
    number = request.get_json().get('number', '').strip()
    if not number: return jsonify({'error': 'empty'}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO op_numbers (number) VALUES (%s)', (number,))
        conn.commit()
        return jsonify({'ok': True})
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return jsonify({'error': 'Уже существует'}), 409
    finally:
        cur.close(); conn.close()

@app.route('/api/settings/numbers/<number>', methods=['DELETE'])
@admin_required
def delete_number(number):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM op_numbers WHERE number = %s', (number,))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/settings/projects', methods=['POST'])
@admin_required
def add_project():
    name = request.get_json().get('name', '').strip()
    if not name: return jsonify({'error': 'empty'}), 400
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('INSERT INTO projects (name) VALUES (%s)', (name,))
        conn.commit()
        return jsonify({'ok': True})
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return jsonify({'error': 'Уже существует'}), 409
    finally:
        cur.close(); conn.close()

@app.route('/api/settings/projects/<name>', methods=['DELETE'])
@admin_required
def delete_project(name):
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM projects WHERE name = %s', (name,))
    conn.commit(); cur.close(); conn.close()
    return jsonify({'ok': True})

@app.route('/api/reset', methods=['POST'])
@admin_required
def reset_data():
    conn = get_db()
    cur = conn.cursor()
    cur.execute('DELETE FROM shifts')
    cur.execute('DELETE FROM call_records')
    conn.commit(); cur.close(); conn.close()
    return jsonify({'ok': True})


# ── CSV EXPORT ────────────────────────────────────────────────
@app.route('/api/export/csv')
@admin_required
def export_csv():
    from flask import Response
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        SELECT cr.date, s.operator, cr.number, s.project,
               cr.total_calls, cr.passed_forms, cr.refusals
        FROM call_records cr
        LEFT JOIN shifts s ON cr.number = s.number AND cr.date = s.date
        ORDER BY cr.date DESC
    ''')
    rows = cur.fetchall()
    cur.close(); conn.close()

    output = io.StringIO()
    output.write('\ufeff')  # BOM for Excel
    writer = csv.writer(output)
    writer.writerow(['Дата','Оператор','Номер','Проект','Звонков','Passed Forms','Отказы','Конверсия %','Бонус'])
    for r in rows:
        t, p = r['total_calls'], r['passed_forms']
        conv = round(p / t * 100, 1) if t > 0 else 0
        writer.writerow([r['date'], r['operator'] or '—', r['number'], r['project'] or '—',
                         t, p, r['refusals'], conv, calc_bonus(p)])
    output.seek(0)
    today = str(datetime.now().date())
    return Response(
        output.getvalue().encode('utf-8'),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=callcenter_{today}.csv'}
    )


# ── INIT & RUN ────────────────────────────────────────────────
with app.app_context():
    if DATABASE_URL:
        init_db()

if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
