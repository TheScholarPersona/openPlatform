/*
 * Copyright 2026 the OpenPlatform authors.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * https://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
package org.openplatform.common.workitems.events;

import org.springframework.amqp.core.TopicExchange;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.amqp.support.converter.DefaultJacksonJavaTypeMapper;
import org.springframework.amqp.support.converter.JacksonJsonMessageConverter;
import org.springframework.amqp.support.converter.MessageConverter;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnClass;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.Map;

/**
 * Propagation of WorkItem events to RabbitMQ. Active if {@code openplatform.work-items.events.amqp.enabled=true}.
 * Follows the OpenWMS pattern of an event propagator that forwards committed domain events to a topic exchange.
 */
@Configuration(proxyBeanMethods = false)
@ConditionalOnClass(RabbitTemplate.class)
@ConditionalOnProperty(prefix = "openplatform.work-items.events.amqp", name = "enabled", havingValue = "true")
class WorkItemEventsConfiguration {

    /** Type id of {@link WorkItemStatusChangedEvent} messages. */
    static final String EVENT_TYPE_STATUS_CHANGED = "openplatform.work-item.status-changed";

    @Bean
    TopicExchange workItemExchange(@Value("${openplatform.work-items.events.amqp.exchange-name:openplatform.work-items}") String name) {
        return new TopicExchange(name, true, false);
    }

    /**
     * JSON converter with a language neutral type id ({@value #EVENT_TYPE_STATUS_CHANGED}) instead of the Java class
     * name in the {@code __TypeId__} header, so that consumers do not depend on Java types.
     */
    @Bean
    MessageConverter workItemMessageConverter() {
        var typeMapper = new DefaultJacksonJavaTypeMapper();
        typeMapper.setIdClassMapping(Map.of(EVENT_TYPE_STATUS_CHANGED, WorkItemStatusChangedEvent.class));
        typeMapper.setTrustedPackages(WorkItemStatusChangedEvent.class.getPackageName());
        var converter = new JacksonJsonMessageConverter();
        converter.setJavaTypeMapper(typeMapper);
        return converter;
    }

    @Bean
    AmqpWorkItemEventPropagator amqpWorkItemEventPropagator(RabbitTemplate rabbitTemplate, TopicExchange workItemExchange) {
        return new AmqpWorkItemEventPropagator(rabbitTemplate, workItemExchange.getName());
    }
}
