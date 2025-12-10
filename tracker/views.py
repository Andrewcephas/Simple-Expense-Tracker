from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from .models import Expense, Category, Profile
from .forms import ExpenseForm
from django.db.models import Sum, Q
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
from .models import Expense, Category, Profile
from .forms import RegisterForm, ProfileForm
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login, logout
from django.contrib.auth import login

def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("dashboard")
    else:
        form = RegisterForm()
    return render(request, "tracker/register.html", {"form": form})


from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from .forms import ProfileForm

@login_required
def profile_settings(request):
    # ensure profile exists
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            return redirect("dashboard")
    else:
        form = ProfileForm(instance=profile)
    return render(request, "tracker/profile_settings.html", {"form": form})

# ----------------------------
# DASHBOARD
# ----------------------------
def _user_expense_qs(request):
    """Return an Expense queryset scoped to the current user if model supports it,
    or scoped via Category.user if Expense has no user field."""
    qs = Expense.objects.all()
    # try filter by Expense.user
    try:
        Expense._meta.get_field('user')
        qs = qs.filter(user=request.user)
        return qs
    except Exception:
        pass
    # fallback: filter by category.user (if exists)
    try:
        Category._meta.get_field('user')
        qs = qs.filter(Q(category__user=request.user) | Q(category__user__isnull=True))
    except Exception:
        pass
    return qs

@login_required
def dashboard(request):
    # ensure profile exists for logged-in user
    if request.user.is_authenticated:
        profile, _ = Profile.objects.get_or_create(user=request.user)
    else:
        profile = None

    # recent and totals
    recent = Expense.objects.select_related('category').order_by('-date')[:8]
    total_expenses = Expense.objects.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    # defaults
    target = Decimal('0.00')
    remaining = None
    alerts = []
    recommendations = []
    percent_spent = 0.0
    top_categories = []

    if request.user.is_authenticated:
        target = Decimal(profile.monthly_target or Decimal('0.00'))

        # this month's start
        today = timezone.now().date()
        month_start = today.replace(day=1)

        # scope expenses to current user if Expense has user; otherwise rely on Category association
        qs = Expense.objects.all()
        try:
            qs = qs.filter(user=request.user)
        except Exception:
            qs = qs.filter(Q(category__user=request.user) | Q(category__user__isnull=True))

        month_spent = qs.filter(date__gte=month_start).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        remaining = float(target - month_spent) if target else None
        percent_spent = float((month_spent / target) * 100) if target and target > 0 else 0.0

        # top categories this month
        raw = qs.filter(date__gte=month_start).values('category__name').annotate(total=Sum('amount')).order_by('-total')[:6]
        for r in raw:
            name = r['category__name'] or 'Uncategorized'
            spent = Decimal(r['total'] or Decimal('0.00'))
            pct_of_target = float((spent / target) * 100) if target and target > 0 else 0.0
            top_categories.append({'category': name, 'spent': float(spent), 'pct_of_target': round(pct_of_target,1)})

        # generate alerts: overall and per-category (80% warning, >=100% danger)
        if target and target > 0:
            if month_spent >= target:
                alerts.append({'level': 'danger', 'msg': f"Monthly target exceeded: ${month_spent} of ${target}"})
            elif month_spent >= target * Decimal('0.9'):
                alerts.append({'level': 'warning', 'msg': f"Close to monthly target: ${month_spent} of ${target} ({percent_spent:.0f}%)"})

        for tc in top_categories:
            if tc['pct_of_target'] >= 100:
                alerts.append({'level': 'danger', 'msg': f"{tc['category']} has used {tc['pct_of_target']}% of your target (${tc['spent']})"})
            elif tc['pct_of_target'] >= 80:
                alerts.append({'level': 'warning', 'msg': f"{tc['category']} is approaching your target ({tc['pct_of_target']}% - ${tc['spent']})"})

    context = {
        'recent_expenses': recent,
        'total_expenses': total_expenses,
        'target': float(target),
        'remaining': remaining,
        'alerts': alerts,
        'recommendations': recommendations,
        'percent_spent': percent_spent,
        'top_categories': top_categories,
    }
    return render(request, 'tracker/dashboard.html', context)


def chart_data(request):
    # Expenses by category
    cats = (
        Expense.objects.values('category__name')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )

    labels_cat = [c['category__name'] or 'Uncategorized' for c in cats]
    data_cat = [float(c['total'] or 0) for c in cats]

    # Monthly totals (last 6 months)
    today = timezone.now().date()
    months = []
    month_labels = []
    monthly_values = []
    for i in range(5, -1, -1):
        month_start = (today.replace(day=1) - timedelta(days=30*i)).replace(day=1)
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        months.append((month_start, month_end))
        month_labels.append(month_start.strftime('%b %Y'))
        total = Expense.objects.filter(date__gte=month_start, date__lte=month_end).aggregate(total=Sum('amount'))['total'] or 0
        monthly_values.append(float(total))

    return JsonResponse({
        'by_category': {'labels': labels_cat, 'data': data_cat},
        'by_month': {'labels': month_labels, 'data': monthly_values},
    })


# ----------------------------
# LIST EXPENSES
# ----------------------------
@login_required
def expense_list(request):
    expenses = Expense.objects.filter(user=request.user)
    return render(request, 'tracker/expense_list.html', {'expenses': expenses})


# ----------------------------
# ADD EXPENSE
# ----------------------------
@login_required
def add_expense(request):
    form = ExpenseForm(request.POST or None)
    # ensure category dropdown shows categories for the current user plus global ones (user is null)
    if 'category' in form.fields:
        if request.user.is_authenticated:
            form.fields['category'].queryset = Category.objects.filter(Q(user=request.user) | Q(user__isnull=True))
        else:
            form.fields['category'].queryset = Category.objects.filter(user__isnull=True)
    if request.method == "POST":
        if form.is_valid():
            exp = form.save(commit=False)
            exp.user = request.user
            exp.save()
            return redirect('expense_list')
    return render(request, 'tracker/expense_form.html', {'form': form, 'title': 'Add Expense'})


# ----------------------------
# EDIT EXPENSE
# ----------------------------
@login_required
def edit_expense(request, pk):
    exp = get_object_or_404(Expense, pk=pk, user=request.user)
    if request.method == "POST":
        form = ExpenseForm(request.POST, instance=exp)
        if form.is_valid():
            form.save()
            return redirect('expense_list')
    else:
        form = ExpenseForm(instance=exp)
    return render(request, 'tracker/expense_form.html', {'form': form, 'title': 'Edit Expense'})


# ----------------------------
# DELETE EXPENSE
# ----------------------------
@login_required
def delete_expense(request, pk):
    exp = get_object_or_404(Expense, pk=pk, user=request.user)
    if request.method == "POST":
        exp.delete()
        return redirect('expense_list')
    return render(request, 'tracker/expense_confirm_delete.html', {'object': exp})


# ----------------------------
# USER SIGNUP
# ----------------------------
def signup(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'registration/signup.html', {'form': form})


# ----------------------------
# LOGOUT USER (YOUR MISSING PART)
# ----------------------------
@login_required
def logout_user(request):
    logout(request)
    return redirect('/accounts/login/')

# ---------------------------- Category Views ----------------------------
@login_required
def category_list(request):
    categories = Category.objects.all()
    return render(request, 'tracker/category_list.html', {'categories': categories})


@login_required
def add_category(request):
    if request.method == "POST":
        name = request.POST.get("name")
        if name:
            Category.objects.create(name=name)
        return redirect('category_list')
    return render(request, "tracker/category_form.html")

