from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView
from .models import Recipient

class RecipientListView(LoginRequiredMixin, ListView):
    model = Recipient
    template_name = 'recipients/recipient_list.html'
    context_object_name = 'recipients'

    def get_queryset(self):
        if self.request.user.is_superuser or self.request.user.groups.filter(name='Manager').exists():
            return Recipient.objects.all()
        return Recipient.objects.filter(owner=self.request.user)

class RecipientCreateView(LoginRequiredMixin, CreateView):
    model = Recipient
    fields = ['email', 'last_name', 'first_name', 'comment']
    template_name = 'recipients/recipient_form.html'
    success_url = reverse_lazy('recipients:list')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

class RecipientUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Recipient
    fields = ['email', 'last_name', 'first_name', 'comment']
    template_name = 'recipients/recipient_form.html'
    success_url = reverse_lazy('recipients:list')

    def test_func(self):
        recipient = self.get_object()
        return self.request.user == recipient.owner

class RecipientDetailView(LoginRequiredMixin, UserPassesTestMixin, DetailView):
    model = Recipient
    template_name = 'recipients/recipient_detail.html'
    context_object_name = 'recipient'

    def test_func(self):
        recipient = self.get_object()
        return (self.request.user == recipient.owner or
                self.request.user.is_superuser or
                self.request.user.groups.filter(name='Manager').exists())

class RecipientDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Recipient
    template_name = 'recipients/recipient_confirm_delete.html'
    success_url = reverse_lazy('recipients:list')

    def test_func(self):
        recipient = self.get_object()
        return self.request.user == recipient.owner