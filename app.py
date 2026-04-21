import re
from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, IntegerField, FloatField, SelectField, TextAreaField, BooleanField
from wtforms.validators import DataRequired, Length, Email, EqualTo, ValidationError, NumberRange
from wtforms.fields import DateField as WTDateField
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from config import Config

app = Flask(__name__)
app.config.from_object(Config)
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录才能访问此页面'
login_manager.login_message_category = 'warning'

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, index=True, nullable=False)
    email = db.Column(db.String(120), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    transactions = db.relationship('Transaction', backref='operator', lazy='dynamic')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.username}>'

class MembershipType(db.Model):
    __tablename__ = 'membership_types'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    price = db.Column(db.Float, nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    members = db.relationship('Member', backref='membership_type', lazy='dynamic')
    
    def __repr__(self):
        return f'<MembershipType {self.name}>'

class Member(db.Model):
    __tablename__ = 'members'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    gender = db.Column(db.String(10), default='未知')
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    address = db.Column(db.String(255))
    membership_type_id = db.Column(db.Integer, db.ForeignKey('membership_types.id'))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    status = db.Column(db.String(20), default='active')
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    transactions = db.relationship('Transaction', backref='member', lazy='dynamic')
    
    def __repr__(self):
        return f'<Member {self.name}>'
    
    def is_active(self):
        return self.status == 'active'
    
    def get_membership_days_remaining(self):
        if not self.end_date:
            return 0
        days_remaining = (self.end_date - datetime.now().date()).days
        return days_remaining
    
    def is_expired(self):
        if not self.end_date:
            return False
        return datetime.now().date() > self.end_date
    
    def is_expiring_soon(self, days=7):
        if not self.end_date:
            return False
        days_remaining = self.get_membership_days_remaining()
        return 0 <= days_remaining <= days
    
    def get_expiration_status(self):
        if not self.end_date:
            return 'unknown'
        days_remaining = self.get_membership_days_remaining()
        if days_remaining < 0:
            return 'expired'
        elif days_remaining <= 7:
            return 'expiring_soon'
        else:
            return 'active'

class Equipment(db.Model):
    __tablename__ = 'equipment'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(64), default='其他')
    quantity = db.Column(db.Integer, default=1)
    purchase_date = db.Column(db.Date)
    purchase_price = db.Column(db.Float)
    status = db.Column(db.String(20), default='available')
    location = db.Column(db.String(120))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Equipment {self.name}>'
    
    def is_available(self):
        return self.status == 'available'

class Transaction(db.Model):
    __tablename__ = 'transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey('members.id'))
    transaction_type = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(20), default='现金')
    transaction_date = db.Column(db.DateTime, default=datetime.utcnow)
    description = db.Column(db.Text)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Transaction {self.transaction_type} - ¥{self.amount}>'

class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=2, max=64)])
    password = PasswordField('密码', validators=[DataRequired()])
    remember = BooleanField('记住我')
    submit = SubmitField('登录')

class RegistrationForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=2, max=64)])
    email = StringField('邮箱', validators=[DataRequired(), Email()])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('确认密码', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('注册')
    
    def validate_username(self, username):
        user = User.query.filter_by(username=username.data).first()
        if user:
            raise ValidationError('用户名已被使用，请选择其他用户名。')
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('邮箱已被注册，请使用其他邮箱。')

class MembershipTypeForm(FlaskForm):
    name = StringField('会员卡类型名称', validators=[DataRequired(), Length(min=2, max=64)])
    price = FloatField('价格', validators=[DataRequired(), NumberRange(min=0)])
    duration_days = IntegerField('有效期（天）', validators=[DataRequired(), NumberRange(min=1)])
    description = TextAreaField('描述')
    submit = SubmitField('保存')

class MemberForm(FlaskForm):
    name = StringField('姓名', validators=[DataRequired(), Length(min=2, max=20)])
    gender = SelectField('性别', choices=[('男', '男'), ('女', '女'), ('未知', '未知')], validators=[DataRequired()])
    phone = StringField('电话', validators=[DataRequired()])
    email = StringField('邮箱', validators=[Email()])
    address = StringField('地址', validators=[Length(max=255)])
    membership_type = SelectField('会员卡类型', coerce=int, validators=[DataRequired()])
    start_date = WTDateField('开始日期', format='%Y-%m-%d', validators=[DataRequired()])
    end_date = WTDateField('结束日期', format='%Y-%m-%d', validators=[DataRequired()])
    status = SelectField('状态', choices=[('active', '活跃'), ('inactive', '非活跃'), ('expired', '已过期')], validators=[DataRequired()])
    notes = TextAreaField('备注')
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(MemberForm, self).__init__(*args, **kwargs)
        self.membership_type.choices = [(mt.id, mt.name) for mt in MembershipType.query.all()]
    
    def validate_name(self, name):
        if not re.match(r'^[\u4e00-\u9fa5]+$', name.data):
            raise ValidationError('姓名只能是中文字符')
        if len(name.data) < 2:
            raise ValidationError('姓名至少需要2个汉字')
        if len(name.data) > 20:
            raise ValidationError('姓名最多20个汉字')
    
    def validate_phone(self, phone):
        if not phone.data:
            raise ValidationError('请输入电话号码')
        if not re.match(r'^1[3-9]\d{9}$', phone.data):
            raise ValidationError('请输入有效的11位手机号码（以1开头）')

class EquipmentForm(FlaskForm):
    name = StringField('设备名称', validators=[DataRequired(), Length(min=2, max=120)])
    category = SelectField('分类', choices=[('有氧设备', '有氧设备'), ('力量设备', '力量设备'), ('自由重量', '自由重量'), ('其他', '其他')], validators=[DataRequired()])
    quantity = IntegerField('数量', validators=[DataRequired(), NumberRange(min=1)])
    purchase_date = WTDateField('购买日期', format='%Y-%m-%d')
    purchase_price = FloatField('购买价格', validators=[NumberRange(min=0)])
    status = SelectField('状态', choices=[('available', '可用'), ('in_use', '使用中'), ('maintenance', '维护中'), ('broken', '损坏')], validators=[DataRequired()])
    location = StringField('存放位置', validators=[Length(max=120)])
    notes = TextAreaField('备注')
    submit = SubmitField('保存')

class TransactionForm(FlaskForm):
    member = SelectField('会员', coerce=int, validators=[DataRequired()])
    transaction_type = SelectField('交易类型', choices=[('charge', '收费'), ('refund', '退费')], validators=[DataRequired()])
    amount = FloatField('金额', validators=[DataRequired(), NumberRange(min=0)])
    payment_method = SelectField('支付方式', choices=[('现金', '现金'), ('微信', '微信'), ('支付宝', '支付宝'), ('银行卡', '银行卡'), ('其他', '其他')], validators=[DataRequired()])
    transaction_date = WTDateField('交易日期', format='%Y-%m-%d', validators=[DataRequired()])
    description = TextAreaField('描述')
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(TransactionForm, self).__init__(*args, **kwargs)
        self.member.choices = [(m.id, m.name) for m in Member.query.all()]

class RenewForm(FlaskForm):
    membership_type = SelectField('会员卡类型', coerce=int, validators=[DataRequired()])
    payment_method = SelectField('支付方式', choices=[('现金', '现金'), ('微信', '微信'), ('支付宝', '支付宝'), ('银行卡', '银行卡'), ('其他', '其他')], validators=[DataRequired()])
    notes = TextAreaField('备注')
    submit = SubmitField('确认续费')
    
    def __init__(self, *args, **kwargs):
        super(RenewForm, self).__init__(*args, **kwargs)
        self.membership_type.choices = [(mt.id, f'{mt.name} - ¥{mt.price} ({mt.duration_days}天)') for mt in MembershipType.query.all()]

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
@login_required
def index():
    total_members = Member.query.count()
    total_equipment = Equipment.query.count()
    total_transactions = Transaction.query.count()
    total_income = db.session.query(db.func.sum(Transaction.amount)).filter(Transaction.transaction_type == 'charge').scalar() or 0
    
    today = datetime.now().date()
    
    expired_members = []
    expiring_soon_members = []
    
    all_members = Member.query.filter(Member.status != 'inactive').all()
    for member in all_members:
        if member.end_date:
            days_remaining = member.get_membership_days_remaining()
            if days_remaining < 0:
                expired_members.append(member)
            elif 0 <= days_remaining <= 7:
                expiring_soon_members.append(member)
    
    return render_template('index.html', 
                          total_members=total_members,
                          total_equipment=total_equipment,
                          total_transactions=total_transactions,
                          total_income=total_income,
                          expired_members=expired_members,
                          expiring_soon_members=expiring_soon_members,
                          today=today)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            flash(f'欢迎回来，{user.username}！', 'success')
            return redirect(next_page or url_for('index'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('login.html', form=form)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('注册成功！现在可以登录了', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已成功登出', 'info')
    return redirect(url_for('login'))

@app.route('/members')
@login_required
def members():
    page = request.args.get('page', 1, type=int)
    members = Member.query.paginate(page=page, per_page=10)
    return render_template('members.html', members=members)

@app.route('/members/add', methods=['GET', 'POST'])
@login_required
def add_member():
    form = MemberForm()
    if form.validate_on_submit():
        member = Member(
            name=form.name.data,
            gender=form.gender.data,
            phone=form.phone.data,
            email=form.email.data,
            address=form.address.data,
            membership_type_id=form.membership_type.data,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            status=form.status.data,
            notes=form.notes.data
        )
        db.session.add(member)
        db.session.commit()
        flash('会员添加成功！', 'success')
        return redirect(url_for('members'))
    
    return render_template('add_member.html', form=form)

@app.route('/members/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_member(id):
    member = Member.query.get_or_404(id)
    form = MemberForm(obj=member)
    
    if form.validate_on_submit():
        form.populate_obj(member)
        db.session.commit()
        flash('会员信息更新成功！', 'success')
        return redirect(url_for('members'))
    
    return render_template('edit_member.html', form=form, member=member)

@app.route('/members/<int:id>/delete', methods=['POST'])
@login_required
def delete_member(id):
    member = Member.query.get_or_404(id)
    db.session.delete(member)
    db.session.commit()
    flash('会员删除成功！', 'success')
    return redirect(url_for('members'))

@app.route('/members/<int:id>/renew', methods=['GET', 'POST'])
@login_required
def renew_member(id):
    member = Member.query.get_or_404(id)
    form = RenewForm()
    
    if form.validate_on_submit():
        membership_type = MembershipType.query.get(form.membership_type.data)
        
        today = datetime.now().date()
        if member.end_date and member.end_date > today:
            new_end_date = member.end_date + timedelta(days=membership_type.duration_days)
        else:
            new_end_date = today + timedelta(days=membership_type.duration_days)
        
        member.membership_type_id = membership_type.id
        member.end_date = new_end_date
        member.status = 'active'
        
        transaction = Transaction(
            member_id=member.id,
            transaction_type='charge',
            amount=membership_type.price,
            payment_method=form.payment_method.data,
            transaction_date=datetime.now(),
            description=f'{member.name} 续费 {membership_type.name}',
            operator_id=current_user.id
        )
        
        db.session.add(transaction)
        db.session.commit()
        
        flash(f'会员 {member.name} 续费成功！新到期日期：{new_end_date}', 'success')
        return redirect(url_for('members'))
    
    return render_template('renew_member.html', form=form, member=member)

@app.route('/membership_types')
@login_required
def membership_types():
    types = MembershipType.query.all()
    return render_template('membership_types.html', types=types)

@app.route('/membership_types/add', methods=['GET', 'POST'])
@login_required
def add_membership_type():
    form = MembershipTypeForm()
    if form.validate_on_submit():
        membership_type = MembershipType(
            name=form.name.data,
            price=form.price.data,
            duration_days=form.duration_days.data,
            description=form.description.data
        )
        db.session.add(membership_type)
        db.session.commit()
        flash('会员卡类型添加成功！', 'success')
        return redirect(url_for('membership_types'))
    
    return render_template('add_membership_type.html', form=form)

@app.route('/membership_types/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_membership_type(id):
    membership_type = MembershipType.query.get_or_404(id)
    form = MembershipTypeForm(obj=membership_type)
    
    if form.validate_on_submit():
        form.populate_obj(membership_type)
        db.session.commit()
        flash('会员卡类型更新成功！', 'success')
        return redirect(url_for('membership_types'))
    
    return render_template('edit_membership_type.html', form=form, membership_type=membership_type)

@app.route('/membership_types/<int:id>/delete', methods=['POST'])
@login_required
def delete_membership_type(id):
    membership_type = MembershipType.query.get_or_404(id)
    db.session.delete(membership_type)
    db.session.commit()
    flash('会员卡类型删除成功！', 'success')
    return redirect(url_for('membership_types'))

@app.route('/equipment')
@login_required
def equipment():
    page = request.args.get('page', 1, type=int)
    equipment_list = Equipment.query.paginate(page=page, per_page=10)
    return render_template('equipment.html', equipment=equipment_list)

@app.route('/equipment/add', methods=['GET', 'POST'])
@login_required
def add_equipment():
    form = EquipmentForm()
    if form.validate_on_submit():
        equipment = Equipment(
            name=form.name.data,
            category=form.category.data,
            quantity=form.quantity.data,
            purchase_date=form.purchase_date.data,
            purchase_price=form.purchase_price.data,
            status=form.status.data,
            location=form.location.data,
            notes=form.notes.data
        )
        db.session.add(equipment)
        db.session.commit()
        flash('设备添加成功！', 'success')
        return redirect(url_for('equipment'))
    
    return render_template('add_equipment.html', form=form)

@app.route('/equipment/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_equipment(id):
    equipment = Equipment.query.get_or_404(id)
    form = EquipmentForm(obj=equipment)
    
    if form.validate_on_submit():
        form.populate_obj(equipment)
        db.session.commit()
        flash('设备信息更新成功！', 'success')
        return redirect(url_for('equipment'))
    
    return render_template('edit_equipment.html', form=form, equipment=equipment)

@app.route('/equipment/<int:id>/delete', methods=['POST'])
@login_required
def delete_equipment(id):
    equipment = Equipment.query.get_or_404(id)
    db.session.delete(equipment)
    db.session.commit()
    flash('设备删除成功！', 'success')
    return redirect(url_for('equipment'))

@app.route('/transactions')
@login_required
def transactions():
    page = request.args.get('page', 1, type=int)
    transactions = Transaction.query.order_by(Transaction.transaction_date.desc()).paginate(page=page, per_page=10)
    return render_template('transactions.html', transactions=transactions)

@app.route('/transactions/add', methods=['GET', 'POST'])
@login_required
def add_transaction():
    form = TransactionForm()
    if form.validate_on_submit():
        transaction = Transaction(
            member_id=form.member.data,
            transaction_type=form.transaction_type.data,
            amount=form.amount.data,
            payment_method=form.payment_method.data,
            transaction_date=form.transaction_date.data,
            description=form.description.data,
            operator_id=current_user.id
        )
        db.session.add(transaction)
        db.session.commit()
        flash('交易记录添加成功！', 'success')
        return redirect(url_for('transactions'))
    
    return render_template('add_transaction.html', form=form)

@app.route('/statistics')
@login_required
def statistics():
    total_members = Member.query.count()
    active_members = Member.query.filter_by(status='active').count()
    total_equipment = Equipment.query.count()
    available_equipment = Equipment.query.filter_by(status='available').count()
    
    total_income = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.transaction_type == 'charge'
    ).scalar() or 0
    
    total_refunds = db.session.query(db.func.sum(Transaction.amount)).filter(
        Transaction.transaction_type == 'refund'
    ).scalar() or 0
    
    net_income = total_income - total_refunds
    
    membership_type_stats = db.session.query(
        MembershipType.name,
        db.func.count(Member.id).label('member_count')
    ).outerjoin(Member).group_by(MembershipType.id).all()
    
    monthly_stats = db.session.query(
        db.func.strftime('%Y-%m', Transaction.transaction_date).label('month'),
        db.func.sum(Transaction.amount).label('total_amount'),
        db.func.count(Transaction.id).label('transaction_count')
    ).group_by('month').order_by('month').limit(6).all()
    
    return render_template('statistics.html',
                          total_members=total_members,
                          active_members=active_members,
                          total_equipment=total_equipment,
                          available_equipment=available_equipment,
                          total_income=total_income,
                          total_refunds=total_refunds,
                          net_income=net_income,
                          membership_type_stats=membership_type_stats,
                          monthly_stats=monthly_stats)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        if User.query.count() == 0:
            admin = User(username='admin', email='admin@gym.com', is_admin=True)
            admin.set_password('admin123')
            db.session.add(admin)
            
            if MembershipType.query.count() == 0:
                basic = MembershipType(name='月卡', price=299.0, duration_days=30, description='每月付费的基础会员')
                quarterly = MembershipType(name='季卡', price=799.0, duration_days=90, description='每季度付费的会员，享受折扣')
                yearly = MembershipType(name='年卡', price=2999.0, duration_days=365, description='年度会员，享受最大折扣')
                
                db.session.add(basic)
                db.session.add(quarterly)
                db.session.add(yearly)
            
            db.session.commit()
            print('数据库初始化完成！')
            print('管理员账号: admin / admin123')
    
    app.run(debug=True, host='0.0.0.0', port=5000)
