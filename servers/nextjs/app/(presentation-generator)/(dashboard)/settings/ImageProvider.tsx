import ImageProviderTest from '@/components/ImageProviderTest'
import ToolTip from '@/components/ToolTip'
import { Button } from '@/components/ui/button'
import { Command, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Select, SelectItem, SelectContent, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { LLMConfig } from '@/types/llm_config'
import OpenAICompatibleImageFields from '@/components/OpenAICompatibleImageFields'
import { GPT_IMAGE_2_QUALITY_OPTIONS, GPT_IMAGE_2_5_QUALITY_OPTIONS, isGPTImage25Provider, IMAGE_PROVIDERS } from '@/utils/providerConstants'
import { Check, ChevronUp, Eye, EyeOff } from 'lucide-react'
import React, { useEffect, useMemo, useState } from 'react'
import { MixpanelEvent, trackEvent } from '@/utils/mixpanel'
import { useTranslations } from 'next-intl'
import { filterOptions } from '@/lib/provider-picker'

const ImageProvider = ({ llmConfig, setLlmConfig }: { llmConfig: LLMConfig, setLlmConfig: (config: any) => void }) => {
    const t = useTranslations('settings.providers')
    const getApiKeyLabel = (provider: { value?: string; apiKeyFieldLabel?: string }) => {
        switch (provider.value) {
            case 'pexels': return t('apiKeyLabels.pexels');
            case 'pixabay': return t('apiKeyLabels.pixabay');
            case 'gpt-image-2':
            case 'gpt-image-2.5-flare':
            case 'gpt-image-2.5-sunburst':
                return t('apiKeyLabels.openai');
            case 'gemini_flash':
            case 'nanobanana_pro':
                return t('apiKeyLabels.google');
            case 'comfyui': return t('apiKeyLabels.comfyuiUrl');
            case 'open_webui': return t('apiKeyLabels.openWebuiUrl');
            case 'openai_compatible': return t('apiKeyLabels.openaiCompatibleUrl');
            default: return provider.apiKeyFieldLabel ?? '';
        }
    };
    const [showApiKey, setShowApiKey] = useState(false);
    const [openImageProviderSelect, setOpenImageProviderSelect] = useState(false);
    const [providerQuery, setProviderQuery] = useState('');
    const filteredProviders = useMemo(
        () => filterOptions(Object.values(IMAGE_PROVIDERS), providerQuery),
        [providerQuery]
    );
    const [openaiCompatListMeta, setOpenaiCompatListMeta] = useState<{
        modelsChecked: boolean
        modelCount: number
    }>({ modelsChecked: false, modelCount: 0 })

    useEffect(() => {
        if (llmConfig.IMAGE_PROVIDER !== 'openai_compatible') {
            setOpenaiCompatListMeta({ modelsChecked: false, modelCount: 0 })
        }
    }, [llmConfig.IMAGE_PROVIDER])
    const isImageGenerationDisabled = llmConfig.DISABLE_IMAGE_GENERATION ?? false;
    const handleChangeImageGenerationDisabled = (value: boolean) => {
        trackEvent(MixpanelEvent.Settings_Provider_Selected, {
            section: "image_provider",
            enabled: !value,
            provider: value ? "disabled" : llmConfig.IMAGE_PROVIDER || "",
        });
        setLlmConfig((prev: any) => ({
            ...prev,
            DISABLE_IMAGE_GENERATION: value
        }));
    }
    const input_field_changed = (value: string, field: string) => {
        setLlmConfig((prev: any) => ({
            ...prev,
            [field]: value
        }));
    }

    const getFieldValue = (field?: string) => {
        if (!field) return "";
        return (llmConfig as Record<string, string | undefined>)[field] || "";
    };

    const updateFieldValue = (field: string | undefined, value: string) => {
        if (!field) return;
        setLlmConfig((prev: any) => ({
            ...prev,
            [field]: value,
        }));
    };

    const renderQualitySelector = (llmConfig: LLMConfig, input_field_changed: (value: string, field: string) => void) => {
        if (llmConfig.IMAGE_PROVIDER === "gpt-image-2") {
            return (
                <div className="w-[205px] me-0 ms-auto">
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                        {t('image.qualityGpt2')}
                    </label>
                    <div className="">
                        <Select value={llmConfig.GPT_IMAGE_2_QUALITY || 'medium'} onValueChange={(value) => input_field_changed(value, "GPT_IMAGE_2_QUALITY")}>
                            <SelectTrigger className="w-full h-12 px-4 py-4 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors hover:border-gray-400 justify-between">
                                <SelectValue placeholder={t('image.quality')} />
                            </SelectTrigger>
                            <SelectContent>
                                {GPT_IMAGE_2_QUALITY_OPTIONS.map((option) => (
                                    <SelectItem key={option.value} value={option.value}>{option.label}</SelectItem>
                                ))}
                            </SelectContent>
                        </Select>

                    </div>
                </div>
            );
        }

        if (isGPTImage25Provider(llmConfig.IMAGE_PROVIDER)) {
            return (
                <div className="w-[205px]">
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                        {t('image.qualityGpt25')}
                    </label>
                    <div className="">
                        <Select
                            value={llmConfig.GPT_IMAGE_2_5_QUALITY || 'medium'}
                            onValueChange={(value) => input_field_changed(value, "GPT_IMAGE_2_5_QUALITY")}
                        >
                            <SelectTrigger

                                className="w-full h-12 px-4 py-4 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors hover:border-gray-400 justify-between">
                                <SelectValue placeholder={t('image.quality')} />
                            </SelectTrigger>
                            <SelectContent>
                                {GPT_IMAGE_2_5_QUALITY_OPTIONS.map((option) => (
                                    <SelectItem key={option.value} value={option.value}>{option.label}</SelectItem>
                                ))}
                            </SelectContent>
                        </Select>

                    </div>
                </div>
            );
        }

        return null;
    };




    return (
        <div className="space-y-6 bg-[#F9F8F8] p-7 rounded-[12px] ">
            {/* API Key Input */}
            <div className="mb-4  bg-white p-10 pt-5 rounded-[12px]">
                <ToolTip content={t('image.toggleTooltip')} className='flex justify-end items-center'>
                    <div className='flex justify-end items-center'>
                        <Switch
                            checked={!isImageGenerationDisabled}
                            className='data-[state=checked]:bg-[#4791FF] data-[state=unchecked]:bg-gray-400'
                            onCheckedChange={(checked) => handleChangeImageGenerationDisabled(!checked)}
                            aria-label={t('image.enable')}
                        />
                    </div>

                </ToolTip>
                <div className='flex items-center justify-between'>


                    <div className=" max-w-[290px] pb-[50px]">
                        <div className='w-[60px] h-[60px] px-[13.5px] py-[14.2px] rounded-[4px] flex items-center justify-center'
                            style={{ backgroundColor: '#F4F3FF' }}
                        >
                            <img src="/image-markup.svg" className='w-full h-full object-cover' alt='image-markup' />
                        </div>
                        <h3 className="text-xl font-normal text-[#191919] py-2.5">{t('image.title')}</h3>
                        <p className=" text-sm  text-gray-500">
                            {t('image.desc')}
                        </p>
                    </div>
                    <div className=' '>

                        <div className='flex items-center justify-end gap-4'>

                            {!isImageGenerationDisabled && (
                                <>
                                    {/* Image Provider Selection */}
                                    <div className="">
                                        <label className="block text-sm font-medium text-gray-700 mb-2">
                                            {t('image.selectLabel')}
                                        </label>
                                        <div className="w-full">
                                            <Popover
                                                open={openImageProviderSelect}
                                                onOpenChange={(nextOpen) => {
                                                    setOpenImageProviderSelect(nextOpen);
                                                    if (nextOpen) setProviderQuery('');
                                                }}
                                            >
                                                <PopoverTrigger asChild>
                                                    <Button
                                                        variant="outline"
                                                        role="combobox"
                                                        aria-expanded={openImageProviderSelect}
                                                        className="w-[222px] h-12 px-4 py-4 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors hover:border-gray-400 justify-between"
                                                    >
                                                        <div className="flex gap-3 items-center">
                                                            <span className="text-sm font-medium text-gray-900">
                                                                {llmConfig.IMAGE_PROVIDER
                                                                    ? IMAGE_PROVIDERS[llmConfig.IMAGE_PROVIDER]?.label || llmConfig.IMAGE_PROVIDER
                                                                    : t('image.selectPlaceholder')}
                                                            </span>
                                                        </div>
                                                        <ChevronUp className="w-4 h-4 text-gray-500" />
                                                    </Button>
                                                </PopoverTrigger>
                                                <PopoverContent
                                                    className="p-0"
                                                    align="start"
                                                    style={{ width: "300px" }}
                                                >
                                                    {/* Filtered here rather than by cmdk (see filterOptions). */}
                                                    <Command shouldFilter={false}>
                                                        <CommandInput
                                                            value={providerQuery}
                                                            onValueChange={setProviderQuery}
                                                            placeholder={t('common.searchProvider')}
                                                        />
                                                        <CommandList>
                                                            {filteredProviders.length === 0 && (
                                                                <div className="py-6 text-center text-sm">{t('common.noProviderFound')}</div>
                                                            )}
                                                            <CommandGroup>
                                                                {filteredProviders.map((provider) => (
                                                                    <CommandItem
                                                                        key={provider.value}
                                                                        value={provider.value}
                                                                        onSelect={(value) => {
                                                                            trackEvent(MixpanelEvent.Settings_Provider_Selected, {
                                                                                section: "image_provider",
                                                                                provider: value,
                                                                            });
                                                                            input_field_changed(value, "IMAGE_PROVIDER");
                                                                            setOpenImageProviderSelect(false);
                                                                        }}
                                                                    >
                                                                        <Check
                                                                            className={llmConfig.IMAGE_PROVIDER === provider.value ? "me-2 h-4 w-4 opacity-100" : "me-2 h-4 w-4 opacity-0"}
                                                                        />
                                                                        <div className="flex gap-3 items-center">
                                                                            <div className="flex flex-col space-y-1 flex-1">
                                                                                <div className="flex items-center justify-between gap-2">
                                                                                    <span className="text-sm font-medium text-gray-900 capitalize">
                                                                                        {provider.label}
                                                                                    </span>
                                                                                </div>
                                                                                <span className="text-xs text-gray-600 leading-relaxed">
                                                                                    {provider.description}
                                                                                </span>
                                                                            </div>
                                                                        </div>
                                                                    </CommandItem>
                                                                ))}
                                                            </CommandGroup>
                                                        </CommandList>
                                                    </Command>
                                                </PopoverContent>
                                            </Popover>
                                        </div>
                                    </div>



                                    {/* Dynamic API Key Input for Image Provider */}
                                    {llmConfig.IMAGE_PROVIDER &&
                                        IMAGE_PROVIDERS[llmConfig.IMAGE_PROVIDER] &&
                                        (() => {
                                            const provider = IMAGE_PROVIDERS[llmConfig.IMAGE_PROVIDER];



                                            if (provider.value === "openai_compatible") {
                                                return (
                                                    <OpenAICompatibleImageFields
                                                        layout="textProviderSettings"
                                                        baseUrl={llmConfig.OPENAI_COMPAT_IMAGE_BASE_URL || ""}
                                                        apiKey={llmConfig.OPENAI_COMPAT_IMAGE_API_KEY || ""}
                                                        model={llmConfig.OPENAI_COMPAT_IMAGE_MODEL || ""}
                                                        onBaseUrlChange={(v) => {
                                                            setLlmConfig((prev: any) => ({ ...prev, OPENAI_COMPAT_IMAGE_BASE_URL: v }));
                                                        }}
                                                        onApiKeyChange={(v) => {
                                                            setLlmConfig((prev: any) => ({ ...prev, OPENAI_COMPAT_IMAGE_API_KEY: v }));
                                                        }}
                                                        onModelChange={(v) => {
                                                            setLlmConfig((prev: any) => ({ ...prev, OPENAI_COMPAT_IMAGE_MODEL: v }));
                                                        }}
                                                        onModelListMetaChange={setOpenaiCompatListMeta}
                                                        size={llmConfig.OPENAI_COMPAT_IMAGE_SIZE || ""}
                                                        onSizeChange={(v) => {
                                                            setLlmConfig((prev: any) => ({ ...prev, OPENAI_COMPAT_IMAGE_SIZE: v }));
                                                        }}
                                                    />
                                                );
                                            }

                                            // Show ComfyUI configuration
                                            if (provider.value === "comfyui") {
                                                return (
                                                    <div className=" space-y-4">
                                                        <div className='w-[205px]'>
                                                            <label className="block text-sm font-medium text-gray-700 mb-2">
                                                                {t('image.comfyUrl')}
                                                            </label>
                                                            <div className="relative">
                                                                <input
                                                                    type="text"
                                                                    placeholder="http://192.168.1.7:8188"
                                                                    className="w-full px-4 py-2.5 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors"
                                                                    value={llmConfig.COMFYUI_URL || ""}
                                                                    onChange={(e) => {
                                                                        input_field_changed(
                                                                            e.target.value,
                                                                            "COMFYUI_URL"
                                                                        );
                                                                    }}
                                                                />
                                                            </div>

                                                        </div>

                                                    </div>
                                                );
                                            }

                                            // Show Open WebUI configuration
                                            if (provider.value === "open_webui") {
                                                return (
                                                    <div className="space-y-4">
                                                        <div className='w-[205px]'>
                                                            <label className="block text-sm font-medium text-gray-700 mb-2">
                                                                {t('image.openWebuiUrl')}
                                                            </label>
                                                            <div className="relative">
                                                                <input
                                                                    type="text"
                                                                    placeholder="http://localhost:3000/api/v1"
                                                                    className="w-full px-4 py-2.5 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors"
                                                                    value={llmConfig.OPEN_WEBUI_IMAGE_URL || ""}
                                                                    onChange={(e) => {
                                                                        input_field_changed(
                                                                            e.target.value,
                                                                            "OPEN_WEBUI_IMAGE_URL"
                                                                        );
                                                                    }}
                                                                />
                                                            </div>
                                                        </div>
                                                    </div>
                                                );
                                            }

                                            // Show API key input for other providers
                                            return (
                                                <div className=" w-[205px]">
                                                    <label className="block text-sm font-medium text-gray-700 mb-2">
                                                        {getApiKeyLabel(provider)}
                                                    </label>
                                                    <div className="relative">
                                                        <input
                                                            type={showApiKey ? 'text' : 'password'}
                                                            placeholder={t('image.apiKeyEnter', { label: getApiKeyLabel(provider) })}
                                                            className="w-full px-4 pe-12 py-2.5 h-12 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors"
                                                            value={getFieldValue(provider.apiKeyField)}
                                                            onChange={(e) =>
                                                                updateFieldValue(
                                                                    provider.apiKeyField,
                                                                    e.target.value
                                                                )
                                                            }
                                                        />
                                                        <button
                                                            type="button"
                                                            onClick={() => setShowApiKey((prev) => !prev)}
                                                            className='absolute inset-y-0 end-0 flex w-12 cursor-pointer items-center justify-center rounded-e-lg text-gray-500 transition-colors hover:text-gray-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500'
                                                            aria-label={showApiKey ? t('common.hideApiKey') : t('common.showApiKey')}
                                                            aria-pressed={showApiKey}
                                                        >
                                                            {showApiKey ? <EyeOff className='w-4 h-4' aria-hidden="true" /> : <Eye className='w-4 h-4' aria-hidden="true" />}
                                                        </button>
                                                    </div>

                                                </div>
                                            );
                                        })()}

                                </>
                            )}
                        </div>
                        {!isImageGenerationDisabled && <div className='flex justify-end items-center mt-[18px]'>

                            {renderQualitySelector(llmConfig, input_field_changed)}
                            {llmConfig.IMAGE_PROVIDER === "open_webui" && (
                                <div className='w-[205px]'>
                                    <label className="block text-sm font-medium text-gray-700 mb-2">
                                        {t('image.apiKeyOptional')}
                                    </label>
                                    <div className="relative">
                                        <input
                                            type={showApiKey ? 'text' : 'password'}
                                            placeholder={t('image.apiKeyPlaceholder')}
                                            className="w-full px-4 pe-12 py-2.5 h-12 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors"
                                            value={llmConfig.OPEN_WEBUI_IMAGE_API_KEY || ""}
                                            onChange={(e) => {
                                                input_field_changed(e.target.value, "OPEN_WEBUI_IMAGE_API_KEY");
                                            }}
                                        />
                                        <button
                                            type="button"
                                            onClick={() => setShowApiKey((prev) => !prev)}
                                            className='absolute inset-y-0 end-0 flex w-12 cursor-pointer items-center justify-center rounded-e-lg text-gray-500 transition-colors hover:text-gray-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500'
                                            aria-label={showApiKey ? t('common.hideApiKey') : t('common.showApiKey')}
                                            aria-pressed={showApiKey}
                                        >
                                            {showApiKey ? <EyeOff className='w-4 h-4' aria-hidden="true" /> : <Eye className='w-4 h-4' aria-hidden="true" />}
                                        </button>
                                    </div>
                                </div>
                            )}
                            {llmConfig.IMAGE_PROVIDER === "comfyui" && <div className='w-full'>
                                <label className="block text-sm font-medium text-gray-700 mb-2">
                                    {t('image.workflow')}
                                </label>
                                <div className="relative">
                                    <textarea
                                        placeholder={t('image.workflowPlaceholder')}
                                        className="w-full px-4 py-2.5 outline-none border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-colors font-mono text-xs"
                                        rows={3}
                                        value={llmConfig.COMFYUI_WORKFLOW || ""}
                                        onChange={(e) => {
                                            input_field_changed(
                                                e.target.value,
                                                "COMFYUI_WORKFLOW"
                                            );
                                        }}
                                    />
                                </div>

                            </div>}
                        </div>}
                    </div>
                </div>
            </div>

            {!isImageGenerationDisabled &&
                llmConfig.IMAGE_PROVIDER === "openai_compatible" &&
                openaiCompatListMeta.modelsChecked &&
                openaiCompatListMeta.modelCount === 0 && (
                    <>
                        <div className="mb-4 rounded-lg border border-yellow-200 bg-yellow-50 p-3">
                            <p className="text-sm text-yellow-800">
                                {t('image.noModels')}
                            </p>
                        </div>
                        <div className="flex w-full justify-end">
                            <div className="w-[205px]">
                                <label className="mb-2 block text-sm font-medium text-gray-700">{t('image.modelId')}</label>
                                <input
                                    type="text"
                                    placeholder={t('image.modelIdPlaceholder')}
                                    className="w-full rounded-lg border border-gray-300 px-4 py-2.5 outline-none transition-colors focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
                                    value={llmConfig.OPENAI_COMPAT_IMAGE_MODEL || ""}
                                    onChange={(e) => {
                                        setLlmConfig((prev: any) => ({
                                            ...prev,
                                            OPENAI_COMPAT_IMAGE_MODEL: e.target.value,
                                        }));
                                    }}
                                />
                            </div>
                        </div>
                    </>
                )}


            <ImageProviderTest config={llmConfig} />

            {/* Web Grounding Toggle - show at the end, below models dropdown */}
            {/* <div className="bg-white flex justify-between items-center p-10 rounded-[12px]">
                <div className=' max-w-[290px]'>

                    <h4 className="text-xl font-normal text-[#191919]">Advanced</h4>
                    <p className="mt-2.5 text-sm  text-gray-500">
                        Configure advanced AI features.
                    </p>
                </div>
                <div className="flex items-center gap-4">

                    <div className="w-[275px]">



                    </div>
                    <div className="w-[295px]"></div>
                </div>

            </div> */}


        </div>
    )
}

export default ImageProvider
