from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render
from django.views.generic import TemplateView


class MapView(TemplateView):
    template_name = "core/map.html"


def register(request):
    if request.user.is_authenticated:
        return redirect("map")
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("map")
    return render(request, "registration/register.html", {"form": form})