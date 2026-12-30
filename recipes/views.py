from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth.decorators import login_required
from django.http import Http404
from .models import PresetRecipe, PresetRecipeStep, SharedRecipe, SharedRecipeStep
from Co_fitting.utils.response_helper import ResponseHelper
from .forms import RecipeForm, SharedRecipeDataForm
from .exceptions import RecipeError
from django.views.generic import DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
import json


def error_response_from(error):
    """RecipeErrorをJSONのエラーレスポンスに変換する"""
    return ResponseHelper.create_error_response(error.error_type, error.message, error.status_code, error.details)


def landing_page(request):
    """ランディングページの表示"""
    return render(request, 'lp.html')


@ensure_csrf_cookie  # 共有APIを呼ぶJavaScriptがCookieからトークンを読む
def index(request):
    """メインページの表示"""
    user = request.user
    shared_token = request.GET.get('shared')

    # 匿名ユーザーの場合は空のリストを返す
    if user.is_anonymous:
        user_preset_recipes = []
        default_preset_recipes = PresetRecipe.default_presets()
    else:
        user_preset_recipes, default_preset_recipes = PresetRecipe.get_preset_recipes_for_user(user)

    shared_recipe_data = SharedRecipe.get_shared_recipe_data(shared_token)

    params = {
        'user_preset_recipes': [recipe.to_dict() for recipe in user_preset_recipes],
        'default_preset_recipes': [recipe.to_dict() for recipe in default_preset_recipes],
        'shared_recipe_data': shared_recipe_data
    }
    return render(request, 'index.html', params)


@login_required
def mypage(request):
    user = request.user
    recipes = PresetRecipe.objects.filter(created_by=user)

    params = {
        'user': user,
        'recipes': recipes,
    }

    return render(request, 'mypage.html', params)


@login_required
def preset_create(request):
    if request.method == 'POST':
        try:
            PresetRecipe.ensure_can_add(request.user)
        except RecipeError:
            messages.error(request, "エラー：プリセットレシピ上限を超過しています")
            recipe_form = RecipeForm()
            return render(request, 'recipes/preset_create.html', {'recipe_form': recipe_form})

        # レシピデータのバリデーション
        recipe_form = RecipeForm(request.POST)
        if recipe_form.is_valid():
            recipe = recipe_form.save(commit=False)

            # Model層のメソッドを使用してレシピとステップを作成
            recipe.create_with_user_and_steps({**request.POST.dict(), **recipe_form.step_data}, request.user)

            return redirect('mypage')
    else:
        recipe_form = RecipeForm()

    return render(request, 'recipes/preset_create.html', {'recipe_form': recipe_form})


@login_required
def preset_edit(request, recipe_id):
    recipe = get_object_or_404(PresetRecipe, id=recipe_id, created_by=request.user)
    steps = PresetRecipeStep.objects.filter(recipe=recipe).order_by('step_number')

    if request.method == 'POST':
        recipe_form = RecipeForm(request.POST, instance=recipe)
        if recipe_form.is_valid():
            updated_recipe = recipe_form.save(commit=False)

            # Model層のメソッドを使用してレシピとステップを更新
            updated_recipe.update_with_steps({**request.POST.dict(), **recipe_form.step_data})

            return redirect('mypage')

        else:
            recipe.refresh_from_db()

    else:
        recipe_form = RecipeForm(instance=recipe)

    return render(request, 'recipes/preset_edit.html', {
        'recipe_form': recipe_form,
        'recipe': recipe,
        'steps': steps
    })


class PresetDeleteView(LoginRequiredMixin, DeleteView):
    model = PresetRecipe

    def get_queryset(self):
        return PresetRecipe.objects.filter(created_by=self.request.user)

    def post(self, request, *args, **kwargs):
        """AJAX削除用のPOSTメソッド"""
        try:
            self.object = self.get_object()
            self.object.delete()
            return ResponseHelper.create_success_response('プリセットを削除しました。')
        except Exception:
            return ResponseHelper.create_error_response('delete_failed', 'プリセットの削除に失敗しました。', 500)


@require_POST
@login_required
def create_shared_recipe(request):
    user = request.user

    try:
        SharedRecipe.ensure_can_share(user)
    except RecipeError as error:
        return error_response_from(error)

    try:
        recipe_data = json.loads(request.body)
    except json.JSONDecodeError:
        return ResponseHelper.create_error_response('invalid_json', 'JSONデータの形式が正しくありません。')
    if not isinstance(recipe_data, dict):
        return ResponseHelper.create_error_response('invalid_json', 'JSONデータの形式が正しくありません。')

    # Form層でデータ検証
    form = SharedRecipeDataForm(recipe_data)
    if not form.is_valid():
        return ResponseHelper.create_validation_error_response(form.errors)

    # 共通関数を使用して共有レシピを作成
    shared_recipe = SharedRecipe.create_shared_recipe_from_data(form.cleaned_data, user)

    share_url = request.build_absolute_uri(f'/?shared={shared_recipe.access_token}')
    return ResponseHelper.create_success_response(
        '共有レシピを作成しました。',
        {
            'url': share_url,
            'access_token': shared_recipe.access_token,
        }
    )


@require_POST
def add_shared_recipe_to_preset(request, token):
    if not request.user.is_authenticated:
        return ResponseHelper.create_authentication_error_response(
            'ログインが必要です。マイプリセットに追加するにはログインしてください。'
        )

    try:
        shared_recipe = SharedRecipe.get_by_token_or_raise(token)
        new_recipe = SharedRecipe.copy_to_preset(shared_recipe, request.user)
    except RecipeError as error:
        return error_response_from(error)

    return ResponseHelper.create_success_response(
        'レシピをマイプリセットに追加しました。',
        {'recipe_id': new_recipe.id}
    )


def shared_recipe_ogp(request, token):
    shared_recipe = SharedRecipe.get_by_token(token)
    if not shared_recipe:
        raise Http404("共有レシピが見つかりません。")
    return render(request, 'recipes/shared_recipe_ogp.html', {'shared_recipe': shared_recipe})


@require_GET
@login_required
def get_user_shared_recipes(request):
    try:
        shared_recipes = SharedRecipe.list_for_user(request.user)
    except Exception:
        return ResponseHelper.create_server_error_response('共有レシピ一覧の取得に失敗しました。')
    return ResponseHelper.create_data_response({'shared_recipes': shared_recipes})


@require_POST
@login_required
def share_preset_recipe(request, recipe_id):
    try:
        recipe = get_object_or_404(PresetRecipe, id=recipe_id, created_by=request.user)

        SharedRecipe.ensure_can_share(request.user)

        # レシピデータを準備（Model層で実行）
        recipe_data = recipe.to_dict()

        # 共通関数を使用して共有レシピを作成
        shared_recipe = SharedRecipe.create_shared_recipe_from_data(recipe_data, request.user)

        return ResponseHelper.create_success_response(
            'プリセットを共有しました。',
            {
                'access_token': shared_recipe.access_token,
            }
        )
    except RecipeError as error:
        return error_response_from(error)
    except Exception:
        return ResponseHelper.create_server_error_response('プリセットの共有に失敗しました。')


@require_http_methods(["DELETE"])
@login_required
def delete_shared_recipe(request, token):
    shared_recipe = SharedRecipe.get_by_token(token)
    if not shared_recipe or shared_recipe.created_by != request.user:
        return ResponseHelper.create_not_found_error_response('共有レシピが見つかりません。')

    try:
        shared_recipe.delete()
    except Exception:
        return ResponseHelper.create_error_response('delete_failed', '共有レシピの削除に失敗しました。', 500)
    return ResponseHelper.create_success_response('共有レシピを削除しました。')


@login_required
def shared_recipe_edit(request, token):
    shared_recipe = get_object_or_404(SharedRecipe, access_token=token, created_by=request.user)
    steps = SharedRecipeStep.objects.filter(recipe=shared_recipe).order_by('step_number')

    if request.method == 'POST':
        # Form層でバリデーション
        recipe_form = RecipeForm(request.POST)
        if recipe_form.is_valid():
            # Model層のメソッドを使用してレシピとステップを更新
            shared_recipe.update_with_steps({**request.POST.dict(), **recipe_form.step_data})

            return redirect('mypage')
        else:
            # フォームエラーの場合は再表示
            steps = SharedRecipeStep.objects.filter(recipe=shared_recipe).order_by('step_number')

    return render(request, 'recipes/shared_recipe_edit.html', {
        'shared_recipe': shared_recipe,
        'steps': steps,
        'recipe_form': recipe_form if request.method == 'POST' else RecipeForm(instance=shared_recipe)
    })


@require_GET
def retrieve_shared_recipe(request, token):
    try:
        shared_recipe = SharedRecipe.get_by_token_or_raise(token)
    except RecipeError as error:
        return error_response_from(error)

    # モデルメソッドを使用してレスポンスデータを構築
    return ResponseHelper.create_data_response(shared_recipe.to_dict())


@require_GET
def get_preset_recipes(request):
    """プリセットレシピデータを取得するAPIエンドポイント"""
    try:
        user = request.user

        # 匿名ユーザーの場合は空のリストを返す
        if user.is_anonymous:
            user_preset_recipes = []
            default_preset_recipes = PresetRecipe.default_presets()
        else:
            user_preset_recipes, default_preset_recipes = PresetRecipe.get_preset_recipes_for_user(user)

        return ResponseHelper.create_data_response({
            'user_preset_recipes': [recipe.to_dict() for recipe in user_preset_recipes],
            'default_preset_recipes': [recipe.to_dict() for recipe in default_preset_recipes]
        })
    except Exception:
        return ResponseHelper.create_server_error_response('プリセットレシピの取得に失敗しました。')
