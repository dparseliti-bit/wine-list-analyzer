import os
import json
import base64
import zipfile
import io
import tempfile
import ssl
import truststore
truststore.inject_into_ssl()
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from PIL import Image
import fitz  # PyMuPDF
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from openai import OpenAI

from models import db, Restaurant, Wine, Supplier, Distributor, BrandReference

load_dotenv()

app = Flask(__name__)
CORS(app)

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///wine_analyzer.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'txt', 'csv', 'xlsx', 'xls'}

US_STATES = [
    'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
    'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
    'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
    'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
    'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY', 'DC'
]

db.init_app(app)

# Initialize OpenAI client
openai_client = None
if os.getenv('OPENAI_API_KEY'):
    openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def parse_wine_list_with_gpt(content, is_image=False, image_data=None):
    """Parse wine list using GPT-4 Vision or GPT-4"""
    if not openai_client:
        return {'error': 'OpenAI API key not configured'}

    system_prompt = """You are a wine list parser. Extract wine information from the provided content.
    Return a JSON array of wines with the following structure:
    [
        {
            "name": "Wine Name with Vintage if available",
            "grape": "Grape variety (e.g., Pinot Noir, Chardonnay, Cabernet Sauvignon)",
            "country": "Country of origin",
            "region": "Wine region",
            "price": "Price as shown"
        }
    ]

    Important:
    - Extract ALL wines from the list
    - If grape variety is not explicitly stated, try to infer it from the wine name or region
    - If information is missing, use null for that field
    - Return ONLY valid JSON, no additional text
    """

    try:
        if is_image and image_data:
            response = openai_client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Parse this wine list image and extract all wine information:"},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{image_data}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=4096
            )
        else:
            response = openai_client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Parse this wine list and extract all wine information:\n\n{content}"}
                ],
                max_tokens=4096
            )

        result = response.choices[0].message.content
        # Clean up the response - remove markdown code blocks if present
        if result.startswith('```'):
            result = result.split('```')[1]
            if result.startswith('json'):
                result = result[4:]
        result = result.strip()

        wines = json.loads(result)
        return {'wines': wines}

    except json.JSONDecodeError as e:
        return {'error': f'Failed to parse wine list: {str(e)}', 'raw': result}
    except Exception as e:
        return {'error': f'Error processing wine list: {str(e)}'}


def lookup_supplier_distributor(wine_name, grape, country, region):
    """Look up supplier and distributor using GPT"""
    if not openai_client:
        return {'supplier': None, 'distributor': None}

    prompt = f"""For the following wine, provide the producer/supplier and a likely US distributor:

    Wine: {wine_name}
    Grape: {grape or 'Unknown'}
    Country: {country or 'Unknown'}
    Region: {region or 'Unknown'}

    Return ONLY a JSON object with this structure:
    {{
        "supplier": "Producer/Winery Name",
        "distributor": "US Distributor Name or null if unknown"
    }}

    If you cannot determine the supplier or distributor, use null for that field.
    Return ONLY valid JSON, no additional text.
    """

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "user", "content": prompt}
            ],
            max_tokens=500
        )

        result = response.choices[0].message.content
        # Clean up the response
        if result.startswith('```'):
            result = result.split('```')[1]
            if result.startswith('json'):
                result = result[4:]
        result = result.strip()

        return json.loads(result)

    except Exception as e:
        print(f"Error looking up supplier/distributor: {e}")
        return {'supplier': None, 'distributor': None}


def pdf_to_base64_images(pdf_bytes):
    """Convert PDF pages to base64-encoded images"""
    images = []
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    for page_num in range(len(doc)):
        page = doc.load_page(page_num)
        # Render at 2x resolution for better OCR
        mat = fitz.Matrix(2, 2)
        pix = page.get_pixmap(matrix=mat)
        img_bytes = pix.tobytes("png")
        b64 = base64.b64encode(img_bytes).decode('utf-8')
        images.append(b64)
    doc.close()
    return images


def parse_pdf_wine_list(pdf_bytes):
    """Parse a PDF wine list by converting pages to images and sending to GPT-4o"""
    if not openai_client:
        return {'error': 'OpenAI API key not configured'}

    images = pdf_to_base64_images(pdf_bytes)
    if not images:
        return {'error': 'Could not extract pages from PDF'}

    system_prompt = """You are a wine list parser. Extract wine information from the provided wine list pages.
    Return a JSON array of wines with the following structure:
    [
        {
            "name": "Wine Name with Vintage if available",
            "grape": "Grape variety (e.g., Pinot Noir, Chardonnay, Cabernet Sauvignon)",
            "country": "Country of origin",
            "region": "Wine region",
            "price": "Price as shown"
        }
    ]

    Important:
    - Extract ALL wines from ALL pages
    - If grape variety is not explicitly stated, try to infer it from the wine name or region
    - If information is missing, use null for that field
    - Return ONLY valid JSON, no additional text
    """

    try:
        # Build message with all page images
        content = [{"type": "text", "text": "Parse this wine list and extract all wine information from all pages:"}]
        for b64_img in images:
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{b64_img}"}
            })

        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content}
            ],
            max_tokens=8192
        )

        result = response.choices[0].message.content
        if result.startswith('```'):
            result = result.split('```')[1]
            if result.startswith('json'):
                result = result[4:]
        result = result.strip()

        wines = json.loads(result)
        return {'wines': wines}

    except json.JSONDecodeError as e:
        return {'error': f'Failed to parse wine list: {str(e)}', 'raw': result}
    except Exception as e:
        return {'error': f'Error processing PDF wine list: {str(e)}'}


def fetch_url_content(url):
    """Fetch content from a URL. Returns (content, content_type)"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        }
        response = requests.get(url, headers=headers, timeout=30, verify=True, allow_redirects=True)
        response.raise_for_status()

        content_type = response.headers.get('Content-Type', '').lower()
        if 'pdf' in content_type or url.lower().split('?')[0].endswith('.pdf'):
            return response.content, 'pdf'
        elif 'image' in content_type:
            return base64.b64encode(response.content).decode('utf-8'), 'image'
        else:
            return response.text, 'text'
    except Exception as e:
        print(f"Error fetching URL {url}: {e}")
        return None, None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/parse', methods=['POST'])
def parse_wine_list():
    """Parse wine list from various inputs"""
    restaurant_name = request.form.get('restaurant_name', '').strip()
    service_type = request.form.get('service_type', 'bottle')  # 'glass' or 'bottle'
    restaurant_state = request.form.get('state', '').strip().upper() or None

    if not restaurant_name:
        return jsonify({'error': 'Restaurant name is required'}), 400

    wines_data = []

    # Handle file upload
    if 'file' in request.files:
        file = request.files['file']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            # Check if it's an image
            if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                with open(filepath, 'rb') as f:
                    image_data = base64.b64encode(f.read()).decode('utf-8')
                result = parse_wine_list_with_gpt(None, is_image=True, image_data=image_data)
            else:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                result = parse_wine_list_with_gpt(content)

            if 'error' in result:
                return jsonify(result), 400
            wines_data = result.get('wines', [])

    # Handle URL
    elif request.form.get('url'):
        url = request.form.get('url')
        content, content_type = fetch_url_content(url)
        if not content:
            return jsonify({'error': 'Failed to fetch URL content'}), 400

        if content_type == 'pdf':
            result = parse_pdf_wine_list(content)
        elif content_type == 'image':
            result = parse_wine_list_with_gpt(None, is_image=True, image_data=content)
        else:
            result = parse_wine_list_with_gpt(content)

        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    # Handle pasted text
    elif request.form.get('text'):
        text = request.form.get('text')
        result = parse_wine_list_with_gpt(text)
        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    # Handle image data (base64)
    elif request.form.get('image_data'):
        image_data = request.form.get('image_data')
        # Remove data URL prefix if present
        if ',' in image_data:
            image_data = image_data.split(',')[1]
        result = parse_wine_list_with_gpt(None, is_image=True, image_data=image_data)
        if 'error' in result:
            return jsonify(result), 400
        wines_data = result.get('wines', [])

    else:
        return jsonify({'error': 'No input provided'}), 400

    # Save to database
    restaurant = Restaurant.query.filter_by(name=restaurant_name).first()
    if not restaurant:
        restaurant = Restaurant(name=restaurant_name, state=restaurant_state)
        db.session.add(restaurant)
        db.session.commit()
    elif restaurant_state and restaurant.state != restaurant_state:
        restaurant.state = restaurant_state
        db.session.commit()

    saved_wines = []
    for wine_data in wines_data:
        wine = Wine(
            name=wine_data.get('name', 'Unknown'),
            grape=wine_data.get('grape'),
            country=wine_data.get('country'),
            region=wine_data.get('region'),
            price=wine_data.get('price'),
            service_type=service_type,
            restaurant_id=restaurant.id
        )
        db.session.add(wine)
        db.session.commit()
        saved_wines.append(wine.to_dict())

    return jsonify({
        'message': f'Successfully parsed {len(saved_wines)} wines',
        'restaurant': restaurant.to_dict(),
        'wines': saved_wines
    })


@app.route('/api/restaurants', methods=['GET'])
def get_restaurants():
    """Get all restaurants"""
    restaurants = Restaurant.query.all()
    return jsonify([r.to_dict() for r in restaurants])


@app.route('/api/restaurants/<int:restaurant_id>/wines', methods=['GET'])
def get_restaurant_wines(restaurant_id):
    """Get wines for a specific restaurant"""
    service_type = request.args.get('service_type')  # Optional filter

    query = Wine.query.filter_by(restaurant_id=restaurant_id)
    if service_type:
        query = query.filter_by(service_type=service_type)

    wines = query.all()
    return jsonify([w.to_dict() for w in wines])


@app.route('/api/restaurants/<int:restaurant_id>/featured', methods=['GET'])
def get_featured_wines(restaurant_id):
    """Get Pinot Noir and Chardonnay wines for a restaurant"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)

    # Get Pinot Noir wines
    pinot_noir = Wine.query.filter_by(restaurant_id=restaurant_id).filter(
        db.or_(
            Wine.grape.ilike('%pinot noir%'),
            Wine.name.ilike('%pinot noir%')
        )
    ).all()

    # Get Chardonnay wines
    chardonnay = Wine.query.filter_by(restaurant_id=restaurant_id).filter(
        db.or_(
            Wine.grape.ilike('%chardonnay%'),
            Wine.name.ilike('%chardonnay%')
        )
    ).all()

    return jsonify({
        'restaurant': restaurant.to_dict(),
        'pinot_noir': [w.to_dict() for w in pinot_noir],
        'chardonnay': [w.to_dict() for w in chardonnay]
    })


@app.route('/api/wines/<int:wine_id>/supplier-distributor', methods=['GET'])
def get_wine_supplier_distributor(wine_id):
    """Get or lookup supplier and distributor for a wine"""
    wine = Wine.query.get_or_404(wine_id)

    # Check if we already have supplier/distributor
    if wine.supplier_id and wine.distributor_id:
        return jsonify(wine.to_dict())

    # Look up missing information
    lookup_result = lookup_supplier_distributor(
        wine.name, wine.grape, wine.country, wine.region
    )

    # Save supplier if found
    if lookup_result.get('supplier') and not wine.supplier_id:
        supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
        if not supplier:
            supplier = Supplier(name=lookup_result['supplier'])
            db.session.add(supplier)
            db.session.commit()
        wine.supplier_id = supplier.id

    # Save distributor if found
    if lookup_result.get('distributor') and not wine.distributor_id:
        distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
        if not distributor:
            distributor = Distributor(name=lookup_result['distributor'])
            db.session.add(distributor)
            db.session.commit()
        wine.distributor_id = distributor.id

    db.session.commit()
    return jsonify(wine.to_dict())


def lookup_brand_reference(wine_name, restaurant_state):
    """Check BrandReference table for supplier/distributor info.
    Returns dict with supplier and distributor, or None if no match."""
    if not wine_name:
        return None

    # Normalize wine name for matching — try exact and fuzzy
    wine_lower = wine_name.lower().strip()

    # Try state-specific match first
    if restaurant_state:
        ref = BrandReference.query.filter(
            db.func.lower(BrandReference.brand_name) == wine_lower,
            BrandReference.state == restaurant_state.upper()
        ).first()
        if ref:
            return {'supplier': ref.supplier, 'distributor': ref.distributor}

    # Fall back to National match
    ref = BrandReference.query.filter(
        db.func.lower(BrandReference.brand_name) == wine_lower,
        db.func.lower(BrandReference.state) == 'national'
    ).first()
    if ref:
        return {'supplier': ref.supplier, 'distributor': ref.distributor}

    return None


@app.route('/api/restaurants/<int:restaurant_id>/wines/with-suppliers', methods=['GET'])
def get_wines_with_suppliers(restaurant_id):
    """Get all wines with supplier/distributor info, looking up if needed"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    wines = Wine.query.filter_by(restaurant_id=restaurant_id).all()

    # Find wines that need lookup
    wines_needing_lookup = [
        w for w in wines if not w.supplier_id or not w.distributor_id
    ]

    # First try BrandReference table, collect remaining for GPT
    wines_needing_gpt = []
    for wine in wines_needing_lookup:
        ref = lookup_brand_reference(wine.name, restaurant.state)
        if ref:
            if ref.get('supplier') and not wine.supplier_id:
                supplier = Supplier.query.filter_by(name=ref['supplier']).first()
                if not supplier:
                    supplier = Supplier(name=ref['supplier'])
                    db.session.add(supplier)
                    db.session.commit()
                wine.supplier_id = supplier.id

            if ref.get('distributor') and not wine.distributor_id:
                distributor = Distributor.query.filter_by(name=ref['distributor']).first()
                if not distributor:
                    distributor = Distributor(name=ref['distributor'])
                    db.session.add(distributor)
                    db.session.commit()
                wine.distributor_id = distributor.id
        else:
            if not wine.supplier_id or not wine.distributor_id:
                wines_needing_gpt.append(wine)

    # Parallel GPT lookup for remaining wines
    if wines_needing_gpt:
        def do_lookup(wine):
            return wine.id, lookup_supplier_distributor(
                wine.name, wine.grape, wine.country, wine.region
            )

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(do_lookup, w): w for w in wines_needing_gpt}
            lookup_results = {}
            for future in as_completed(futures):
                wine_id, result = future.result()
                lookup_results[wine_id] = result

        for wine in wines_needing_gpt:
            lookup_result = lookup_results.get(wine.id, {})

            if lookup_result.get('supplier') and not wine.supplier_id:
                supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
                if not supplier:
                    supplier = Supplier(name=lookup_result['supplier'])
                    db.session.add(supplier)
                    db.session.commit()
                wine.supplier_id = supplier.id

            if lookup_result.get('distributor') and not wine.distributor_id:
                distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
                if not distributor:
                    distributor = Distributor(name=lookup_result['distributor'])
                    db.session.add(distributor)
                    db.session.commit()
                wine.distributor_id = distributor.id

    db.session.commit()

    results = [w.to_dict() for w in wines]

    return jsonify({
        'restaurant': restaurant.to_dict(),
        'wines': results
    })


@app.route('/api/wines', methods=['GET'])
def get_all_wines():
    """Get all wines across all restaurants"""
    wines = Wine.query.all()
    return jsonify([w.to_dict() for w in wines])


@app.route('/api/wines/<int:wine_id>', methods=['PUT'])
def update_wine(wine_id):
    """Update a wine's supplier, distributor, or other fields"""
    wine = Wine.query.get_or_404(wine_id)
    data = request.get_json()

    # Update supplier if provided
    if 'supplier' in data:
        supplier_name = data['supplier']
        if supplier_name:
            supplier = Supplier.query.filter_by(name=supplier_name).first()
            if not supplier:
                supplier = Supplier(name=supplier_name)
                db.session.add(supplier)
                db.session.commit()
            wine.supplier_id = supplier.id
        else:
            wine.supplier_id = None

    # Update distributor if provided
    if 'distributor' in data:
        distributor_name = data['distributor']
        if distributor_name:
            distributor = Distributor.query.filter_by(name=distributor_name).first()
            if not distributor:
                distributor = Distributor(name=distributor_name)
                db.session.add(distributor)
                db.session.commit()
            wine.distributor_id = distributor.id
        else:
            wine.distributor_id = None

    # Update other fields if provided
    for field in ['name', 'grape', 'country', 'region', 'price', 'service_type']:
        if field in data:
            setattr(wine, field, data[field])

    db.session.commit()
    return jsonify(wine.to_dict())


@app.route('/api/wines/<int:wine_id>/refresh-supplier', methods=['POST'])
def refresh_wine_supplier(wine_id):
    """Force re-lookup of supplier and distributor for a wine"""
    wine = Wine.query.get_or_404(wine_id)

    lookup_result = lookup_supplier_distributor(
        wine.name, wine.grape, wine.country, wine.region
    )

    if lookup_result.get('supplier'):
        supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
        if not supplier:
            supplier = Supplier(name=lookup_result['supplier'])
            db.session.add(supplier)
            db.session.commit()
        wine.supplier_id = supplier.id

    if lookup_result.get('distributor'):
        distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
        if not distributor:
            distributor = Distributor(name=lookup_result['distributor'])
            db.session.add(distributor)
            db.session.commit()
        wine.distributor_id = distributor.id

    db.session.commit()
    return jsonify(wine.to_dict())


@app.route('/api/restaurants/<int:restaurant_id>/refresh-suppliers', methods=['POST'])
def refresh_all_suppliers(restaurant_id):
    """Force re-lookup of all supplier/distributor info for a restaurant"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    wines = Wine.query.filter_by(restaurant_id=restaurant_id).all()

    def do_lookup(wine):
        return wine.id, lookup_supplier_distributor(
            wine.name, wine.grape, wine.country, wine.region
        )

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(do_lookup, w): w for w in wines}
        lookup_results = {}
        for future in as_completed(futures):
            wine_id, result = future.result()
            lookup_results[wine_id] = result

    for wine in wines:
        lookup_result = lookup_results.get(wine.id, {})

        if lookup_result.get('supplier'):
            supplier = Supplier.query.filter_by(name=lookup_result['supplier']).first()
            if not supplier:
                supplier = Supplier(name=lookup_result['supplier'])
                db.session.add(supplier)
                db.session.commit()
            wine.supplier_id = supplier.id

        if lookup_result.get('distributor'):
            distributor = Distributor.query.filter_by(name=lookup_result['distributor']).first()
            if not distributor:
                distributor = Distributor(name=lookup_result['distributor'])
                db.session.add(distributor)
                db.session.commit()
            wine.distributor_id = distributor.id

    db.session.commit()
    return jsonify({
        'restaurant': restaurant.to_dict(),
        'wines': [w.to_dict() for w in wines]
    })


@app.route('/api/wines/<int:wine_id>', methods=['DELETE'])
def delete_wine(wine_id):
    """Delete a wine"""
    wine = Wine.query.get_or_404(wine_id)
    db.session.delete(wine)
    db.session.commit()
    return jsonify({'message': 'Wine deleted successfully'})


@app.route('/api/restaurants/<int:restaurant_id>', methods=['DELETE'])
def delete_restaurant(restaurant_id):
    """Delete a restaurant and all its wines"""
    restaurant = Restaurant.query.get_or_404(restaurant_id)
    db.session.delete(restaurant)
    db.session.commit()
    return jsonify({'message': 'Restaurant deleted successfully'})


@app.route('/download')
def download_app():
    """Download the application as a zip file"""
    memory_file = io.BytesIO()

    # Files to include in the zip
    files_to_include = [
        'app.py',
        'models.py',
        'requirements.txt',
        '.env.example',
        'README.md',
        'templates/index.html',
        'static/css/style.css',
        'static/js/app.js',
    ]

    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for file_path in files_to_include:
            full_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), file_path)
            if os.path.exists(full_path):
                zf.write(full_path, f'wine-list-analyzer/{file_path}')

        # Add empty uploads directory with .gitkeep
        zf.writestr('wine-list-analyzer/uploads/.gitkeep', '')

    memory_file.seek(0)

    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name='wine-list-analyzer.zip'
    )


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)
