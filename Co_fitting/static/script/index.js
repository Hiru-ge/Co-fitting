'use strict';
$(document).ready(function() {
    // テンプレートから埋め込まれた氷量
    const iceGFromDbElement = document.getElementById('ice_g_from_db');
    const ice_gFromDB = iceGFromDbElement?.dataset?.iceG || null;

    // ========================================
    // 定数定義
    // ========================================

    const INDEX_CONFIG = {
        REDIRECT_DELAY_MS: 1500,        // リダイレクトまでの遅延時間
        PASSWORD_REDIRECT_DELAY_MS: 2000 // パスワード変更後のリダイレクト遅延時間
    };

    // ========================================
    // ユーティリティ関数
    // ========================================

    // 入力補助関数(豆量, 総湯量, 比率): 引数を2つ渡すと、残りの1つを計算して返す
    // 配列として渡すことで、渡したい引数だけを明示的に指定できる(「総湯量は渡さない」のようなこともできるはず)
    function brewParameterCompleter([bean_g, water_ml, ratio]) {
        if(bean_g && water_ml){
            ratio = (water_ml / bean_g).toFixed(1);
            return ratio;
        }else if(bean_g && ratio){
            water_ml = (bean_g * ratio).toFixed(1);
            return water_ml;
        }else if(water_ml && ratio){
            bean_g = (water_ml / ratio).toFixed(1);
            return bean_g;
        }
    }

    function inputError_Detector([pourTimes, originSumWater, targetBean, targetWater]) {
        let defaultMessage = '【入力不備】<br>'; // エラーメッセージの初期値(エラーが検知されるとこれに追加されていく)
        let errorMessage = defaultMessage;
        if (!pourTimes){
            errorMessage += '･変換前投数<br>';
        }
        if (!originSumWater){
            errorMessage += '･変換前レシピ<br>';
        }
        if (!targetBean){
            errorMessage += '･変換前豆量<br>';
        }
        if (!targetWater){
            errorMessage += '･変換前総湯量<br>';
        }

        if(errorMessage !== defaultMessage){
            ModalWindow.showError(errorMessage);
            return 'Error';
        }
    }

    // ========================================
    // プリセットレシピ関連
    // ========================================

    let presetRecipesCache = null;

    async function loadPresetRecipes() {
        if (presetRecipesCache) {
            return presetRecipesCache;
        }

        try {
            const response = await fetch('/recipes/api/preset-recipes/');
            if (!response.ok) throw new Error('プリセットレシピの取得に失敗しました');

            presetRecipesCache = await response.json();
            return presetRecipesCache;
        } catch (error) {
            console.error('プリセットレシピの読み込みエラー:', error);
            return { user_preset_recipes: [], default_preset_recipes: [] };
        }
    }

    async function getPresetRecipeData(presetId) {
        const data = await loadPresetRecipes();
        const PresetRecipesJSON = data.default_preset_recipes.concat(data.user_preset_recipes);
        for (var i = 0; i < PresetRecipesJSON.length; i++) {
            if (PresetRecipesJSON[i].id == presetId) {
                return PresetRecipesJSON[i];
            }
        }
        return null;
    }

    function activate_preset(recipe){
        $('#pour-times-input').val(recipe.len_steps);
        const InputPourTimes = $('#pour-times-input').val();
        const CurrentPourTimes = $('.origin-process').children().length;
        adjust_origin_recipe_form_length(InputPourTimes, CurrentPourTimes);

        $('#ice-check').prop('checked', recipe.is_ice).change();
        $('#ice_g').val(recipe.ice_g)
        $('#bean-input').val(recipe.bean_g);

        recipe.steps.forEach(step => {
            $(`.pour-step${step.step_number} .minutes`).val(String(step.minute));
            $(`.pour-step${step.step_number} .seconds`).val(String(step.seconds).padStart(2, '0'));
            $(`.pour-step${step.step_number} .pour-ml`).val(String(step.total_water_ml_this_step).padStart(2, '0'));
        });

        let selectedRecipeSumWater;
        if (recipe.ice_g) {
            selectedRecipeSumWater = Number(recipe.water_ml) + Number(recipe.ice_g);
        } else {
            selectedRecipeSumWater = recipe.water_ml;
        }
        const OriginRatio = brewParameterCompleter([recipe.bean_g, selectedRecipeSumWater, '']);
        $('#origin-ratio').html(OriginRatio);
        $('#ratio-target').val(OriginRatio);    // ターゲット比率を自動転記
        updateTotalOutput();

        displayMemo(recipe.memo);
    }

    // 豆量・湯量・秒数の表示桁数を整えるための関数
    function normalizePresetInputs() {
        if (!iceGFromDbElement) return;

        const beanValue = $('#bean-input').val();
        if (beanValue) {
            $('#bean-input').val(Math.round(parseFloat(beanValue)));
        }

        $('.pour-ml').each(function() {
            const waterValue = $(this).val();
            if (waterValue) {
                $(this).val(Math.round(parseFloat(waterValue)));
            }
        });

        $('.seconds').each(function() {
            const currentValue = $(this).val();
            if (currentValue && currentValue.length === 1) {
                $(this).val(currentValue.padStart(2, '0'));
            }
        });

        if (typeof updateTotalOutput === 'function') {
            updateTotalOutput();
        }
    }
    normalizePresetInputs();

    // ========================================
    // レシピフォーム・UI更新関連
    // ========================================

    function adjust_origin_recipe_form_length(InputPourTimes, CurrentPourTimes){
        if (InputPourTimes > CurrentPourTimes) {
            for (let i = CurrentPourTimes; i < InputPourTimes; i++) {
                let processInput = `
                    <div class="pour-step${i + 1}">
                        <label>${i + 1}投目</label>
                        <input type="number" class="minutes" name="step${i + 1}_minute" min="0" max="59"   maxlength="1" required>:<input type="number" class="seconds" name="step${i + 1}_second" min="0" max="59" maxlength="2" required>
                        <input type="number" class="pour-ml wide-input" name="step${i + 1}_water" min="1"  maxlength="3" required> ml
                    </div>`
                    ;
                $('.origin-process').append(processInput);
            }
        } else if (InputPourTimes < CurrentPourTimes) {
            for (let i = CurrentPourTimes; i > InputPourTimes && i > 1; i--) { // i>1 : 1投目は消さない
                $(`.pour-step${i}`).remove();
            }
        }
    }

    function updateTotalOutput() {
        const PourTimes = $('#pour-times-input').val();
        let OriginSumWater = 0;
        if (PourTimes) {
            OriginSumWater = Number($(`.pour-step${PourTimes}`).children('.pour-ml').val());
        }
        let ice_g = 0;
        let isIceMode = $('html').hasClass('ice-mode');
        if(isIceMode){
            ice_g = Number($('#ice_g').val());
        }
        const totalOutput = OriginSumWater + ice_g;
        $('.origin-total-output').html(totalOutput);

        const convertedWaterTotal_ml = Number($('.water-output').html());
        const convertedIce_g = Number($('.ice-output').html());
        if (isIceMode) {
            $('.converted-total-output').html(convertedWaterTotal_ml + convertedIce_g);
        } else {
            $('.converted-total-output').html(convertedWaterTotal_ml);
        }
    }

    function updateOriginRatio() {
        updateTotalOutput();
        const PourTimes = $('#pour-times-input').val();
        let OriginSumWater = $(`.pour-step${PourTimes}`).children('.pour-ml').val();
        let isIceMode = $('#ice-check').prop('checked');
        if(isIceMode){
            OriginSumWater = Number(OriginSumWater) + Number($('#ice_g').val());
        }
        const OriginBean = $('#bean-input').val();
        if (OriginBean && OriginSumWater) {
            const OriginRatio = brewParameterCompleter([/*豆量=*/OriginBean, /*総湯量=*/OriginSumWater, /*比率=*/'']);
            $('#origin-ratio').html(OriginRatio);
            $('#ratio-target').val(OriginRatio);    // ターゲット比率を自動転記
        }
    }

    // ========================================
    // アイスモード関連
    // ========================================

    function apply_ice_mode(isIce, ice_gFromDB){
            // 当初は.show()と.hide()で表示を切り替えていたが、フォームの自動フォーカスが効かなくなるため、html()で中身を書き換えることにした
            let iceInputDivText= `
            <label for="ice_g">レシピの氷量(g): </label>
            <input type="number" id="ice_g" class="wide-input" name="ice_g" maxlength="3"> g
        `;
        if(isIce==true){
            $('.ice_g-div').html(iceInputDivText);
            $('.ice-mode-show').show();
            $('html, header, footer').addClass('ice-mode'); // アイスモード時のスタイル変更用
            if(ice_gFromDB!=null){
                // マイプリセット編集画面でDBから氷量が渡された場合、氷量は入力欄確保後に明示的に格納(そうしないとvalueを格納できなかった)
                $('#ice_g').val(ice_gFromDB);
            }
        }else{
            $('.ice_g-div').html('');
            $('.ice-mode-show').hide();
            $('html, header, footer').removeClass('ice-mode');  // アイスモード時のスタイル変更用
        }

        updateTotalOutput();
    }

    // ========================================
    // レシピ変換関連
    // ========================================

    function collectConversionParameters() {
        let pourTimes = $('#pour-times-input').val();
        let originWaterTotal_ml = $(`.pour-step${pourTimes}`).children('.pour-ml').val();
        let ice_g = 0;  // ice_gの初期値は0としてNanを防ぎ、ice-modeなら正しい値で更新する
        if($('#ice-check').prop('checked')){
            ice_g = $('#ice_g').val();
        }

        let targetBean_g, targetWaterTotal_ml, convertRate;
        if($('#magnification').val()){ // 変換率が手動入力されている場合は、それを採用して変換する
            convertRate = $('#magnification').val();
            targetBean_g = $('#bean-input').val()*convertRate;
            targetWaterTotal_ml = originWaterTotal_ml*convertRate;
        }else{
            targetBean_g = $('#bean-target').val();
            targetWaterTotal_ml = $('#water-target').val();
            convertRate = targetWaterTotal_ml / (Number(originWaterTotal_ml) + Number(ice_g));
        }
        updateTotalOutput();

        if(inputError_Detector([pourTimes, originWaterTotal_ml, targetBean_g, targetWaterTotal_ml])=='Error'){
            return;
        }
        return [pourTimes, originWaterTotal_ml, ice_g, targetBean_g, convertRate];
    }

    function recipeConverter(pourTimes, convertRate, isShowPercentage = false) {
        const DefaultOutput = `
            <tr>
                <th>経過時間</th>
                <th>注湯量</th>
                <th>総注湯量</th>
                ${isShowPercentage ? '<th>%</th>' : ''}
            </tr>
        `;
        let Output = DefaultOutput;
        let totalWater_mls=[0], minutes=["0"], seconds=["00"], input_pour_mls=[0],convertedPour_mls=[0];
        for(let i = 1; i <= pourTimes; i++){
            minutes.push(String($(`.pour-step${i}`).children('.minutes').val()).padStart(2, '0'));
            seconds.push(String($(`.pour-step${i}`).children('.seconds').val()).padStart(2, '0'));
            input_pour_mls.push($(`.pour-step${i}`).children('.pour-ml').val());
            totalWater_mls.push(Math.trunc(input_pour_mls[i] * convertRate));

            convertedPour_mls.push(Math.trunc(totalWater_mls[i] - totalWater_mls[i-1]));
        }

        for (let i = 1; i <= pourTimes; i++) {
            let percentage = Math.trunc(((totalWater_mls[i]/totalWater_mls[pourTimes])*100));
            Output += `
                <tr>
                    <td>${minutes[i]}:${seconds[i]}</td>
                    <td>${convertedPour_mls[i]} ml</td>
                    <td>${totalWater_mls[i]} ml</td>
                    ${isShowPercentage ? `<td>${percentage} %</td>` : ''}
                </tr>
            `;
        }
        updateTotalOutput();

        return Output;
    }

    // ========================================
    // メモ表示関連
    // ========================================

    function displayMemo(memo) {
        if (memo && memo.trim() !== '') {
            $('#origin-memo-text').text(memo);
            $('#converted-memo-text').text(memo);
            $('.memo-section').show();
        } else {
            $('#origin-memo-text').text('');
            $('#converted-memo-text').text('');
            $('.memo-section').hide();
        }
    }

    // ========================================
    // 共有機能関連
    // ========================================

    function showLoginPrompt() {
        const content = `
            <p>共有機能はログインユーザー限定機能です！<br>新規登録・ログインしていきませんか？</p>
            <div class="modal-actions">
                <button id="login-redirect-confirm-btn" class="btn btn-primary">ログイン</button>
                <button type="button" class="btn btn-secondary" data-modal-close>キャンセル</button>
            </div>
        `;

        const modal = ModalWindow.createAndShow('login-prompt-modal', 'ログインが必要です', content);

        modal.find('#login-redirect-confirm-btn').on('click', function() {
            window.location.href = '/users/login/';
        });
    }

    function showRecipeNameModal() {
        ModalWindow.showRecipeNameInput((recipeName) => {
            shareRecipe(recipeName);
        });
    }

    function shareRecipe(recipeName) {
        $('#share-recipe-btn').prop('disabled', true);

        const recipeData = {
            name: recipeName,
            bean_g: parseFloat($('.bean-output').text()),
            water_ml: parseFloat($('.water-output').text()),
            is_ice: $('html').hasClass('ice-mode'),
            ice_g: parseFloat($('.ice-output').text()) || 0,
            len_steps: parseInt($('#pour-times-input').val()),
            steps: []
        };

        const rows = $('.recipe-output tr').not(':first'); // 1行目はヘッダーなので除外
        rows.each(function(index) {
            const cols = $(this).find('td');
            if (cols.length < 3) return; // 列数が3より少ないことはあり得ないので、そういったおかしな場合は早期リターン

            const [minute, seconds] = cols.eq(0).text().split(':').map(n => parseInt(n, 10));
            const cumulative_water_ml = parseFloat(cols.eq(2).text());

            recipeData.steps.push({
                step_number: index + 1,
                minute: minute,
                seconds: seconds,
                total_water_ml_this_step: cumulative_water_ml
            });
        });

        $.ajax({
            url: '/recipes/api/shared-recipes/create/',
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCSRFToken()
            },
            data: JSON.stringify(recipeData),
            success: function(response) {
                if (typeof gtag === 'function') {
                    gtag('event', 'share_recipe', {
                        'recipe_name': recipeData.name
                    });
                }

                const shareUrl = `${window.location.origin}/recipes/share/${response.access_token}/`;
                shareToSocialMedia(shareUrl, recipeData);
            },
            error: function(xhr) {
                if (xhr.status === 401) {
                    ModalWindow.showError('ログインが必要です。');
                } else if (xhr.status === 429) {
                    const data = xhr.responseJSON;
                    ModalWindow.showShareLimit(data);
                } else if (xhr.status === 400) {
                    const data = xhr.responseJSON;
                    ModalWindow.showError(data.message || '入力データに問題があります。');
                } else {
                    ModalWindow.showError('共有URLの生成に失敗しました。');
                }
            },
            complete: function() {
                $('#share-recipe-btn').prop('disabled', false);
            }
        });
    }

    async function shareToSocialMedia(shareUrl, recipeData) {
        const shareData = {
            title: 'Co-fitting レシピ',
            text: `Co-fittingからレシピを共有しました! #Cofitting`,
            url: shareUrl
        };

        if (navigator.share) {
            try {
                await navigator.share(shareData);
            } catch (err) {
                // キャンセル時は何もせず、それ以外のエラーはコピーに切り替える
                if (err.name !== 'AbortError') {
                    fallbackToClipboard(shareUrl);
                }
            }
        } else {
            fallbackToClipboard(shareUrl);
        }
    }

    function fallbackToClipboard(shareUrl) {
        navigator.clipboard.writeText(shareUrl).then(function() {
            ModalWindow.showSuccess(`共有URLがクリップボードにコピーされました！<br><br>${shareUrl}`);
        }).catch(function() {
            ModalWindow.showError(`共有URLのコピーに失敗しました。<br><br>${shareUrl}`);
        });
    }

    // ========================================
    // 共有レシピ受信関連
    // ========================================

    function showSharedRecipeModal(recipeData) {
        const content = `
            <div class="shared-recipe-details">
                <h3></h3>
                <p><strong>豆量:</strong> <span>${recipeData.bean_g}g</span></p>
                <p><strong>総湯量:</strong> <span>${recipeData.water_ml}ml</span></p>
                ${recipeData.is_ice ? `<p><strong>氷量:</strong> <span>${recipeData.ice_g}g</span></p>` : ''}
                <p><strong>ステップ数:</strong> <span>${recipeData.len_steps}ステップ</span></p>
            </div>
            <div class="modal-actions">
                <button id="add-to-preset-btn" class="btn btn-primary">追加</button>
                <button id="cancel-shared-btn" class="btn btn-secondary" data-modal-close>キャンセル</button>
            </div>
        `;

        const modal = ModalWindow.createAndShow('shared-recipe-modal', 'マイプリセットに追加しますか？', content);
        // レシピ名は他人が入力した値なので、HTMLとして解釈させない
        modal.find('.shared-recipe-details h3').text(recipeData.name);
    }

    function addSharedRecipeToPreset(token) {
        $('#add-to-preset-btn').prop('disabled', true).text('追加中...');

        $.ajax({
            url: `/recipes/api/shared-recipes/${token}/add-to-preset/`,
            method: 'POST',
            headers: {
                'X-CSRFToken': getCSRFToken()
            },
            success: function(response) {
                ModalWindow.hide('shared-recipe-modal');
                ModalWindow.showSuccess(response.message);

                // プリセット情報を更新するため、変換ページにリダイレクト
                setTimeout(function() {
                    window.location.href = '/';
                }, INDEX_CONFIG.REDIRECT_DELAY_MS);
            },
            error: function(xhr) {
                let errorMessage = 'レシピの追加に失敗しました。';

                if (xhr.status === 401) {
                    const data = xhr.responseJSON;
                    if (data && data.error === 'authentication_required') {
                        errorMessage = data.message;
                    } else {
                        errorMessage = 'ログインが必要です。マイプリセットに追加するにはログインしてください。';
                    }
                    $('#error-actions').show();
                } else if (xhr.status === 400) {
                    const data = xhr.responseJSON;
                    if (data.error === 'preset_limit_exceeded') {
                        errorMessage = 'プリセットの保存上限に達しました。既存のプリセットを整理してください。';
                    }
                } else if (xhr.status === 404) {
                    errorMessage = 'この共有リンクは存在しません。';
                } else if (xhr.status === 410) {
                    errorMessage = 'この共有リンクは期限切れです。';
                }

                ModalWindow.showError(errorMessage);
            },
            complete: function() {
                $('#add-to-preset-btn').prop('disabled', false).html('追加');
            }
        });
    }

    function showSharedRecipeIfExist() {
        let sharedRecipeData = null;
        const sharedRecipeScript = document.getElementById('shared_recipe_data');
        if (sharedRecipeScript) {
            try {
                sharedRecipeData = JSON.parse(sharedRecipeScript.textContent);
            } catch (e) {
                console.error('共有レシピデータのパースに失敗:', e);
            }
        }

        if (sharedRecipeData) {
            if (sharedRecipeData.error) {
                ModalWindow.showError(sharedRecipeData.message);
            } else {
                if (typeof gtag === 'function') {
                    gtag('event', 'shared_recipe_view', {
                        'access_token': sharedRecipeData.access_token,
                        'recipe_name': sharedRecipeData.name
                    });
                }
                showSharedRecipeModal(sharedRecipeData);
            }
        }
    }
    showSharedRecipeIfExist();

    // ========================================
    // イベントハンドラ
    // ========================================

    // --- アイスモード関連 ---
    $('#ice-check, #is_ice').on('change', function(){
        apply_ice_mode(this.checked, /*ice_gFromDB=*/null)
    });

    if ($('#is_ice').prop('checked')) {
        apply_ice_mode(true, ice_gFromDB)
    }

    // --- プリセット関連 ---
    $('.preset-button').on('click', async function() {
        const presetId = $(this).attr('id');
        const recipe = await getPresetRecipeData(presetId);
        if (recipe) {
            darken_selected_button('preset-button', presetId);
            activate_preset(recipe);
        }
    });

    // --- フォーム関連 ---
    $('#pour-times-input').on('change', function(){
        const InputPourTimes = $('#pour-times-input').val();
        const CurrentPourTimes = $('.origin-process').children().length;
        adjust_origin_recipe_form_length(InputPourTimes, CurrentPourTimes);
    });

    // 元レシピ内のinputは動的に生成されるため、イベント委譲で動的にバインドする必要がある
    $('.origin-process').on('change', 'input', updateOriginRatio);
    // 氷量の入力欄はアイスモードに切り替えた後で生成されるため、親要素に委譲する
    $('.ice_g-div').on('change', '#ice_g', updateOriginRatio);
    $('#bean-input').on('change', updateOriginRatio);

    // 変換目標入力欄の入力補助(豆量･総湯量･比率のどれか2つを入力すると、残り1つを計算して補完する)
    $('.targetBrewParameter').on('change', function(){
        let targetBean = $('#bean-target').val();
        let targetWater = $('#water-target').val();
        let targetRatio = $('#ratio-target').val();
        if (!targetBean){
            targetBean = brewParameterCompleter(['', targetWater, targetRatio]);
            $('#bean-target').val(targetBean);
        }else if (!targetWater){
            targetWater = brewParameterCompleter([targetBean, '', targetRatio]);
            $('#water-target').val(targetWater);
        }else if (!targetRatio){
            targetRatio = brewParameterCompleter([targetBean, targetWater, '']);
            $('#ratio-target').val(targetRatio);
        }
    });

    $('.clear-button').on('click', function(e){
        e.preventDefault(); // ページ遷移を防ぐ
        $('#bean-target, #water-target, #ratio-target').val('');
    });

    // --- レシピ変換関連 ---
    $('.convert-button').on('click', function(e){
        e.preventDefault(); // ページ遷移を防ぐ

        let [pourTimes, originWaterTotal_ml, ice_g, targetBean_g, convertRate] = collectConversionParameters();

        // GA4カスタムイベント: recipe_convert
        if (typeof gtag === 'function') {
            const targetWaterTotal_ml = Math.trunc(originWaterTotal_ml * convertRate);
            gtag('event', 'recipe_convert', {
                'origin_water': Number(originWaterTotal_ml),
                'target_water': targetWaterTotal_ml,
                'is_ice_mode': $('html').hasClass('ice-mode')
            });
        }

        $('.bean-output').text(Math.trunc(targetBean_g*10)/10);
        $('.water-output').text(Math.trunc((originWaterTotal_ml*convertRate)*10)/10);
        let isIceMode = $('html').hasClass('ice-mode');
        if(isIceMode){
            let convertedIce_g = Math.trunc(ice_g*convertRate);
            $('.ice-output').text(convertedIce_g);
        }

        const isShowPercentage = $('#percentage-check').prop('checked');
        const ConvertedRecipe = recipeConverter(pourTimes, convertRate, isShowPercentage);
        $('.recipe-output').html(ConvertedRecipe);

        const originMemo = $('#origin-memo-text').text();
        if (originMemo && originMemo.trim() !== '') {
            $('#converted-memo-text').text(originMemo);
            $('.memo-section').show();
        } else {
            $('#converted-memo-text').text('');
            $('.memo-section').hide();
        }

    });

    // --- 共有関連 ---
    $('#share-recipe-btn').on('click', function() {
        const isLoggedIn = document.getElementById('is-logged-in')?.dataset?.loggedIn === 'true';
        if (!isLoggedIn) {
            showLoginPrompt();
            return;
        }

        const hasConvertedRecipe = $('.bean-output').text().trim() !== '';
        if (!hasConvertedRecipe) {
            ModalWindow.showError('変換後レシピがありません。先にレシピを変換してください。');
            return;
        }

        showRecipeNameModal();
    });

    // --- 共有レシピ受信関連 ---
    $(document).on('click', '#add-to-preset-btn', function() {
        const sharedRecipeData = JSON.parse(document.getElementById('shared_recipe_data')?.textContent || 'null');
        if (sharedRecipeData && !sharedRecipeData.error) {
            addSharedRecipeToPreset(sharedRecipeData.access_token);
        }
    });

    $(document).on('click', '#cancel-shared-btn', function() {
        ModalWindow.hide('shared-recipe-modal');
    });

    // --- モーダル関連 ---
    $('#close-shared-modal, #close-success-modal, #close-error-modal, #close-success-btn, #close-error-btn').on('click', function() {
        const modalId = $(this).closest('.modal').attr('id');
        ModalWindow.hide(modalId);
        if ($(this).attr('id') === 'close-error-modal' || $(this).attr('id') === 'close-error-btn') {
            $('#error-actions').hide();
            $('#login-redirect-btn').hide();
        }
    });

    $('#login-redirect-btn').on('click', function() {
        window.location.href = '/users/login/';
    });

    $('.accordion-item').hide();
    $('.accordion-head').on('click', function() {
        $(this).children('.accordion-toggle').toggleClass('rotate-90');
        $(this).next().children('.accordion-item').slideToggle(300);
    });

    $('.memo-section').hide();

    // --- プリセット保存関連 ---
    $('#preset-create-form, #preset-edit-form').on('submit', function() {
        if (typeof gtag === 'function') {
            const presetName = $('#preset-name-input').val();
            gtag('event', 'preset_save', {
                'preset_name': presetName,
                'is_shared': false
            });
        }
    });

    $('#preset-create-form').on('submit', function() {
        if (typeof gtag === 'function') {
            const presetName = $('#preset-name-input').val();
            gtag('event', 'add_new_preset', {
                'preset_name': presetName
            });
        }
    });

});
