from flask import Flask, render_template, request, redirect, session, url_for, flash
import boto3
import botocore

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # Replace with secure key in production

# --------------------------
# Helper Functions
# --------------------------

def get_session():
    if 'access_key' in session and 'secret_key' in session:
        return boto3.Session(
            aws_access_key_id=session['access_key'],
            aws_secret_access_key=session['secret_key']
        )
    return None

def get_regions(boto_session):
    ec2 = boto_session.client('ec2', region_name='us-east-1')
    regions = ec2.describe_regions()['Regions']
    return [r['RegionName'] for r in regions]

def list_vpcs(boto_session, region):
    ec2 = boto_session.client('ec2', region_name=region)
    response = ec2.describe_vpcs()
    return response.get('Vpcs', [])

def create_vpc(boto_session, region, cidr_block):
    ec2 = boto_session.client('ec2', region_name=region)
    response = ec2.create_vpc(CidrBlock=cidr_block)
    return response['Vpc']['VpcId']

def delete_vpc(boto_session, region, vpc_id):
    ec2 = boto_session.client('ec2', region_name=region)
    ec2.delete_vpc(VpcId=vpc_id)

def create_subnet(boto_session, region, vpc_id, cidr_block):
    ec2 = boto_session.client('ec2', region_name=region)
    response = ec2.create_subnet(VpcId=vpc_id, CidrBlock=cidr_block)
    return response['Subnet']['SubnetId']

# --------------------------
# Routes
# --------------------------

@app.route('/')
def login():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def do_login():
    access_key = request.form['access_key']
    secret_key = request.form['secret_key']
    try:
        # Test credentials
        session['access_key'] = access_key
        session['secret_key'] = secret_key
        boto_session = get_session()
        get_regions(boto_session)
        return redirect(url_for('index'))
    except botocore.exceptions.ClientError:
        flash("Invalid AWS credentials")
        return redirect(url_for('login'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/home', methods=['GET'])
def index():
    boto_session = get_session()
    if not boto_session:
        return redirect(url_for('login'))
    regions = get_regions(boto_session)
    return render_template('index.html', regions=regions)

@app.route('/vpcs', methods=['POST'])
def vpcs():
    region = request.form['region']
    session['selected_region'] = region
    boto_session = get_session()
    vpcs = list_vpcs(boto_session, region)
    return render_template('vpcs.html', region=region, vpcs=vpcs)

@app.route('/create_vpc', methods=['POST'])
def create_vpc_route():
    region = session.get('selected_region')
    cidr_block = request.form['cidr_block']
    boto_session = get_session()
    vpc_id = create_vpc(boto_session, region, cidr_block)
    flash(f"✅ Created VPC: {vpc_id}")
    return redirect(url_for('index'))

@app.route('/delete_vpc', methods=['POST'])
def delete_vpc_route():
    region = session.get('selected_region')
    vpc_id = request.form['vpc_id']
    boto_session = get_session()
    delete_vpc(boto_session, region, vpc_id)
    flash(f"🗑️ Deleted VPC: {vpc_id}")
    return redirect(url_for('index'))

@app.route('/create_subnet', methods=['POST'])
def create_subnet_route():
    region = session.get('selected_region')
    vpc_id = request.form['vpc_id']
    cidr_block = request.form['subnet_cidr']
    boto_session = get_session()
    subnet_id = create_subnet(boto_session, region, vpc_id, cidr_block)
    flash(f"📦 Created Subnet: {subnet_id}")
    return redirect(url_for('index'))
@app.route('/create_network_resources', methods=['POST'])
def create_network_resources():
    if 'access_key' not in session:
        return redirect(url_for('login'))

    region = session.get('region')
    access_key = session['access_key']
    secret_key = session['secret_key']

    ec2 = boto3.client('ec2', region_name=region,
                       aws_access_key_id=access_key,
                       aws_secret_access_key=secret_key)

    vpc_id = request.form['vpc_id']
    subnet_id = request.form['subnet_id']

    try:
        # Create Internet Gateway
        igw = ec2.create_internet_gateway()
        igw_id = igw['InternetGateway']['InternetGatewayId']

        # Attach IGW to VPC
        ec2.attach_internet_gateway(InternetGatewayId=igw_id, VpcId=vpc_id)

        # Create Route Table
        rt = ec2.create_route_table(VpcId=vpc_id)
        rt_id = rt['RouteTable']['RouteTableId']

        # Add route to IGW
        ec2.create_route(
            RouteTableId=rt_id,
            DestinationCidrBlock='0.0.0.0/0',
            GatewayId=igw_id
        )

        # Associate Route Table with Subnet
        ec2.associate_route_table(RouteTableId=rt_id, SubnetId=subnet_id)

        flash(f"✅ IGW {igw_id}, Route Table {rt_id} created and associated with Subnet {subnet_id}.")
    except Exception as e:
        flash(f"❌ Error: {str(e)}")

    return redirect(url_for('vpcs'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
