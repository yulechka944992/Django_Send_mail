from django.views.decorators.cache import cache_page
from django.views.decorators.vary import vary_on_cookie
from django.utils.decorators import method_decorator

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.utils import timezone

from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView, TemplateView
from django.contrib import messages

from recipients.models import Recipient
from .forms import CampaignForm
from .models import Message, Campaign, Attempt
from .services import send_campaign


# для уменьшения повторяющегося кода создала миксины
class IsOwnerMixin(UserPassesTestMixin):
    def test_func(self):
        obj = self.get_object()
        return self.request.user == obj.owner


class CanViewMixin(UserPassesTestMixin):
    def test_func(self):
        obj = self.get_object()
        return (self.request.user == obj.owner or
                self.request.user.is_superuser or
                self.request.user.groups.filter(name='Manager').exists())


class MessageListView(LoginRequiredMixin, ListView):
    model = Message
    template_name = 'mailings/message_list.html'
    context_object_name = 'messages'

    @method_decorator(cache_page(60 * 5))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

class MessageCreateView(CreateView):
    model = Message
    fields = ['subject', 'body']
    template_name = 'mailings/message_form.html'
    success_url = reverse_lazy('mailings:message_list')

class MessageDetailView(DetailView):
    model = Message
    template_name = 'mailings/message_detail.html'
    context_object_name = 'message'

class MessageUpdateView(UpdateView):
    model = Message
    fields = ['subject', 'body']
    template_name = 'mailings/message_form.html'
    success_url = reverse_lazy('mailings:message_list')

class MessageDeleteView(DeleteView):
    model = Message
    template_name = 'mailings/message_confirm_delete.html'
    success_url = reverse_lazy('mailings:message_list')


class CampaignListView(LoginRequiredMixin, ListView):
    model = Campaign
    template_name = 'mailings/campaign_list.html'
    context_object_name = 'campaigns'

    def get_queryset(self):
        if self.request.user.is_superuser or self.request.user.groups.filter(name='Manager').exists():
            queryset = Campaign.objects.all()
        else:
            queryset = Campaign.objects.filter(owner=self.request.user)

        for campaign in queryset:
            campaign.update_status()
        return queryset

class CampaignCreateView(CreateView):
    model = Campaign
    form_class = CampaignForm
    template_name = 'mailings/campaign_form.html'
    success_url = reverse_lazy('mailings:campaign_list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

class CampaignDetailView(LoginRequiredMixin, CanViewMixin, DetailView):
    model = Campaign
    template_name = 'mailings/campaign_detail.html'
    context_object_name = 'campaign'

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        obj.update_status()
        return obj

class CampaignUpdateView(LoginRequiredMixin, IsOwnerMixin, UpdateView):
    model = Campaign
    form_class = CampaignForm
    template_name = 'mailings/campaign_form.html'
    success_url = reverse_lazy('mailings:campaign_list')

class CampaignDeleteView(LoginRequiredMixin, IsOwnerMixin, DeleteView):
    model = Campaign
    template_name = 'mailings/campaign_confirm_delete.html'
    success_url = reverse_lazy('mailings:campaign_list')


@login_required
def start_campaign(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)

    if not (request.user == campaign.owner or request.user.is_superuser):
        raise PermissionDenied("Вы не можете запускать чужую рассылку.")

    is_success, result_message = send_campaign(campaign)
    campaign.update_status()

    if is_success:
        messages.success(request, result_message)
    else:
        messages.error(request, result_message)

    return redirect('mailings:campaign_detail', pk=campaign.pk)


class HomePageView(TemplateView):
    template_name = 'home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        context['total_campaigns'] = Campaign.objects.count()

        context['active_campaigns_count'] = Campaign.objects.filter(
            start_time__lte=now,
            end_time__gte=now,
            status='Запущена'
        ).count()

        context['total_recipients'] = Recipient.objects.count()

        return context


class StatisticsView(LoginRequiredMixin, TemplateView):
    template_name = 'mailings/statistics.html'

    @method_decorator(cache_page(60))
    @method_decorator(vary_on_cookie)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if self.request.user.is_superuser:
            user_attempts = Attempt.objects.all()
        else:
            user_attempts = Attempt.objects.filter(mailing__owner=self.request.user)

        context['total_messages'] = user_attempts.count()

        campaign_ids = user_attempts.values_list('mailing', flat=True).distinct()

        success_campaigns = 0
        failed_campaigns = 0

        for cid in campaign_ids:
            attempts_for_campaign = user_attempts.filter(mailing_id=cid)
            if attempts_for_campaign.filter(status='Не успешно').exists():
                failed_campaigns += 1
            else:
                success_campaigns += 1

        context['total_campaigns'] = campaign_ids.count()
        context['success_campaigns'] = success_campaigns
        context['failed_campaigns'] = failed_campaigns

        return context


class StopCampaignView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return (self.request.user.is_superuser or
                self.request.user.groups.filter(name='Manager').exists())

    def post(self, request, pk):
        campaign = get_object_or_404(Campaign, pk=pk)

        campaign.end_time = timezone.now()
        campaign.save()
        campaign.update_status()

        messages.warning(request, f"Рассылка #{campaign.pk} принудительно остановлена менеджером.")
        return redirect('mailings:campaign_detail', pk=campaign.pk)